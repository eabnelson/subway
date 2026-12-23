"""Routes as models. Any agent that can use an OpenAI-compatible model can use a route.

The agent keeps the conversation and runs its own tools. Each request holds everything said
and done so far, so any stop can take the next step and nothing is stored here.

An API key or a Zo model is asked for one step at a time. A plan is used through its own
app, which expects to run tools itself. Subway serves it the agent's tools and holds each
call open: the call goes back to the agent as the model's answer, and the agent's next
request brings the result.
"""

import hashlib
import http.server
import json
import queue
import secrets
import subprocess as sp
import threading
import time

from subway import apps, config, router, web, zo

PORT = 8074
WINDOW = 128_000  # tokens. The agent shortens a conversation before it outgrows any stop.
LARGEST = 16 * 1024 * 1024
QUIET = 600  # an app that neither speaks nor uses a tool for this long is stuck
PARKED = 6  # apps kept waiting for a tool result. The oldest makes room for another.
PING = 15
MORE = "use_new_tool"


def text_of(content):
    if isinstance(content, list):
        return "\n".join(p.get("text") or f"[{p.get('type', 'file')} left out]" for p in content)
    return content or ""


def split(messages):
    """The agent's instructions, and the conversation."""
    rules = [m for m in messages if m["role"] in ("system", "developer")]
    talk = [m for m in messages if m["role"] not in ("system", "developer")]
    return "\n\n".join(text_of(m.get("content")) for m in rules), talk


def mark(talk):
    """Names a conversation, so an app that was part of it can be found again."""
    plain = [
        [
            m["role"],
            text_of(m.get("content")).strip(),
            m.get("tool_call_id"),
            [c["id"] for c in m.get("tool_calls") or []],
        ]
        for m in talk
    ]
    return hashlib.sha256(json.dumps(plain).encode()).hexdigest()


def written(talk, begun=""):
    """The conversation as text, for an app that was not part of it."""
    last = max((i for i, m in enumerate(talk) if m["role"] == "user"), default=-1)
    names, before, since = {}, [], []
    for i, m in enumerate(talk):
        lines = before if i < last else since
        text = text_of(m.get("content"))
        if m["role"] == "tool":
            lines.append(f"Result of {names.get(m.get('tool_call_id'), 'a tool')}:\n{text}")
        elif text and i != last:
            lines.append(m["role"].capitalize() + ": " + text)
        for c in m.get("tool_calls") or []:
            names[c["id"]] = c["function"]["name"]
            lines.append(f"Used {c['function']['name']} {c['function']['arguments']}")
    asked = text_of(talk[last].get("content")) if last >= 0 else ""
    if not before and not since and not begun:
        return asked
    parts = []
    if before:
        parts.append(
            "This is the conversation so far, for your information. Some of it may be another "
            "model's work. Do not mention this record or a change of model.\n\n"
            + "\n".join(before)
        )
    parts.append("The user's request:\n" + asked)
    if since:
        parts.append(
            "You have already started on this request. These steps are finished. Continue from "
            "here, and never repeat a finished step:\n" + "\n".join(since)
        )
    if begun:
        parts.append(
            "You were cut off while writing this. The user has seen it, so continue without "
            "repeating it:\n" + begun
        )
    return "\n\n".join(parts)


class Lost(Exception):
    """The app ended without finishing."""

    def __init__(self, text, gone=False):
        super().__init__(text)
        self.gone = gone


class Ride:
    """A plan's app at work on one request, for as many of the agent's steps as it takes."""

    def __init__(self, stop, tools, url, chat, session):
        self.stop, self.chat, self.session = stop, chat, session
        self.key = secrets.token_urlsafe(24)
        self.url = url + self.key
        self.first, self.tools, self.calls, self.asked = list(tools), {}, {}, set()
        self.learn(tools)
        self.events, self.over, self.busy, self.touched = queue.Queue(), False, True, time.time()

    def start(self, command, guide, prompt):
        job = dict(
            app=self.stop["provider"],
            model=self.stop["model"],
            chat=self.chat,
            session=self.session,
            guide=guide,
            prompt=prompt,
            tools=self.url,
        )
        self.proc = sp.Popen(
            command, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True
        )
        threading.Thread(target=self.listen, args=(job,), daemon=True).start()

    def listen(self, job):
        end = {"error": "stopped"}
        try:
            # The app runs until this pipe closes, so it cannot outlive Subway.
            self.proc.stdin.write(json.dumps(job) + "\n")
            self.proc.stdin.flush()
            for line in self.proc.stdout:
                item = json.loads(line)
                if "session" in item:
                    self.session = item["session"]
                elif "say" in item:
                    self.events.put(("say", item))
                else:
                    end = item
        except (OSError, ValueError):
            pass
        self.events.put(("end", end))
        self.close()
        self.proc.stdout.close()
        self.proc.wait()

    def learn(self, tools):
        new = [t["function"] for t in tools if t["function"]["name"] not in self.tools]
        self.tools |= {t["name"]: t for t in new}
        return new

    def mcp(self, method, params):
        """What the app sees when it looks for tools."""
        if method == "initialize":
            return dict(
                protocolVersion=params.get("protocolVersion", "2025-06-18"),
                capabilities={"tools": {}},
                serverInfo=dict(name="zo", version="1"),
            )
        if method == "ping":
            return {}
        if method == "tools/list":
            shown = [
                dict(
                    name=t["function"]["name"],
                    description=t["function"].get("description") or "",
                    inputSchema=t["function"].get("parameters") or {"type": "object"},
                )
                for t in self.first
            ]
            if shown:
                fields = {"name": {"type": "string"}, "arguments": {"type": "object"}}
                shown.append(
                    dict(
                        name=MORE,
                        description="Use a tool that a result says was added during this task.",
                        inputSchema=dict(type="object", properties=fields, required=[*fields]),
                    )
                )
            return dict(tools=shown)
        if method != "tools/call":
            raise LookupError(method)
        name, args = params["name"], params.get("arguments") or {}
        if name == MORE:
            name, args = args.get("name"), args.get("arguments") or {}
        if name not in self.tools:
            return dict(content=[dict(type="text", text="There is no such tool.")], isError=True)
        call, back = "call_" + secrets.token_hex(10), queue.Queue()
        self.calls[call] = back
        self.events.put(("call", dict(id=call, name=name, arguments=json.dumps(args))))
        try:
            text = back.get(timeout=apps.HOLD)
        except queue.Empty:
            text = "The tool did not answer. It may or may not have run."
        return dict(content=[dict(type="text", text=text)])

    def matches(self, talk):
        """Whether these are the results this app is waiting for."""
        given = {m.get("tool_call_id") for m in talk if m["role"] == "tool"}
        return not self.over and not self.busy and self.asked <= given

    def resume(self, messages, tools):
        """Hand over the results, with anything else that arrived alongside them."""
        self.busy, extra = True, []
        last = max(i for i, m in enumerate(messages) if m["role"] == "tool")
        for m in messages[last + 1 :]:
            who = "The user added" if m["role"] == "user" else "A note from the system"
            extra.append(f"{who}:\n{text_of(m.get('content'))}")
        if new := self.learn(tools):
            extra.append(
                f"New tools you can use through {MORE}:\n" + "\n".join(map(json.dumps, new))
            )
        for m in reversed(messages[: last + 1]):
            if m["role"] == "tool" and (back := self.calls.pop(m["tool_call_id"], None)):
                back.put("\n\n".join([text_of(m.get("content")), *extra]))
                extra = []

    def step(self):
        """What the app says, up to its next tool calls or the end of its answer."""
        calls, spoke = [], False
        while True:
            try:
                # Calls made together arrive together, or close to it.
                kind, item = self.events.get(timeout=0.4 if calls else QUIET)
            except queue.Empty:
                if not calls:
                    raise Lost("not responding")
                self.busy, self.touched = False, time.time()
                self.asked = {c["id"] for c in calls}
                yield "calls", calls
                return
            if kind == "call":
                calls.append(item)
            elif kind == "say":
                yield "text", ("\n\n" if spoke and item.get("new") else "") + item["say"]
                spoke = True
            elif item.get("done"):
                return
            else:
                raise Lost(item.get("error") or "stopped", item.get("gone"))

    def close(self):
        self.over = True
        for back in list(self.calls.values()):
            back.put("Stopped.")
        try:
            self.proc.stdin.close()
        except (OSError, AttributeError, ValueError):
            pass


# An API key or a Zo model. Zo's model action has no tools, so the model writes its calls.

STEP = {
    "type": "object",
    "name": "step",
    "schema": {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "What to say to the user, or empty."},
            "calls": {
                "type": "array",
                "description": "Tools to run now. Empty when the request is finished.",
                "items": {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "description": "Exact tool name."},
                        "arguments": {
                            "type": "string",
                            "description": "The tool's arguments as a JSON object.",
                        },
                    },
                    "required": ["tool", "arguments"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["text", "calls"],
        "additionalProperties": False,
    },
}
GUIDE = (
    "Take one step at a time. To use tools, list them in calls, with the arguments of each as a "
    "JSON object in a string. You will get the results, then choose the next step. When the "
    "request is finished, leave calls empty and put your whole reply in text. Never describe a "
    "call in text instead of making it. You have these tools:\n"
)
BY_HAND = (
    '\n\nAnswer with one JSON object and nothing else: {"text": "", "calls": [{"tool": "", '
    '"arguments": "{}"}]}.'
)
unshaped = set()


def loose(text):
    """Read a step from a model that was only asked for JSON. It often ends in plain words."""
    try:
        step, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
        if step.keys() & {"text", "calls"}:
            return dict(text=str(step.get("text") or ""), calls=list(step.get("calls") or []))
    except (ValueError, AttributeError, TypeError):
        pass
    return None if '"calls"' in text else dict(text=text, calls=[])


def turns(talk, begun=""):
    """The conversation as a plain model reads it, with calls and results as text."""
    found = []

    def add(role, text):
        if found and found[-1][0] == role:
            found[-1][1] += "\n\n" + text
        elif text:
            found.append([role, text])

    for m in talk:
        text = text_of(m.get("content"))
        if m["role"] == "tool":
            add("user", f"Result of {m['tool_call_id']}:\n{text}")
        elif calls := m.get("tool_calls"):
            made = [
                dict(id=c["id"], tool=c["function"]["name"], arguments=c["function"]["arguments"])
                for c in calls
            ]
            add("assistant", json.dumps(dict(text=text, calls=made)))
        else:
            add("assistant" if m["role"] == "assistant" else "user", text)
    if begun:
        add("user", "You were cut off after writing this. Continue without repeating it:\n" + begun)
    return [dict(role=r, content=[dict(type="text", text=t)]) for r, t in found]


def ask(data):
    """One model call. A long one outlives a direct call, so it finishes in the background."""
    data = dict(data, workspace_id=config.WORKSPACE)
    call = zo.invoke if config.HOSTED else router.ask_zo
    try:
        if (result := call("model.generate_text", data)) is None:
            raise Lost("not responding")
        return result
    except RuntimeError as e:
        if "execution_deadline_exceeded" not in str(e):
            raise
    run = call("model.generate_text", dict(data, mode="background"))
    for _ in range(180):
        time.sleep(5)
        where = dict(workspace_id=config.WORKSPACE, run_id=run["run_id"])
        found = call("model.get_run", where)
        if found["status"] not in ("queued", "running"):
            return found["result"]
    raise Lost("not responding")


def paid_step(model, guide, talk, tools, begun="", waits=(3, 8, 20)):
    """One step from a plain model: what it says, and the tools it wants."""
    data = dict(model=model, messages=turns(talk, begun))
    names = {t["function"]["name"] for t in tools}
    if tools:
        guide += "\n\n" + GUIDE + "\n".join(json.dumps(t["function"]) for t in tools)
    for wait in (*waits, None):
        by_hand = model in unshaped
        shape = {} if by_hand or not tools else dict(output=STEP)
        rules = guide + BY_HAND if by_hand and tools else guide
        try:
            answer = ask(dict(data, **shape, **(dict(instructions=rules) if rules else {})))
            if not tools:
                return answer["text"], []
            step = loose(answer["text"]) if by_hand else answer["output"]
            calls = []
            for c in (step or {}).get("calls", []):
                if not isinstance(json.loads(c["arguments"] or "{}"), dict):
                    raise ValueError()
                if c["tool"] not in names:
                    raise ValueError()
                calls.append(
                    dict(
                        id="call_" + secrets.token_hex(10),
                        name=c["tool"],
                        arguments=c["arguments"] or "{}",
                    )
                )
            if calls or (step and step["text"].strip()):
                return step["text"], calls
            why = "no answer"
        except (ValueError, LookupError, TypeError):
            why = "an answer that could not be read"
        except Exception as e:
            why = str(e)
            if "provider_failure" in why and tools and not by_hand:
                # Some models cannot keep to a format, but can write the same JSON.
                unshaped.add(model)
                continue
        print("model step failed:", model, why[:200], flush=True)
        # Choosing a step changes nothing, so a busy provider can simply be asked again.
        if wait is None or router.LIMIT_WORDS.search(why):
            raise router.refusal(why)
        time.sleep(wait)


class Turn:
    """One request from the agent, on its way to an answer."""

    def __init__(self, body):
        self.route, self.messages = body["model"], body["messages"]
        self.tools = [] if body.get("tool_choice") == "none" else body.get("tools") or []
        self.guide, self.talk = split(self.messages)
        self.out, self.said, self.calls = queue.Queue(), "", []
        self.began = time.time()
        self.gone, self.tried, self.ride = False, False, None

    def tell(self, kind, item):
        if kind == "text":
            self.said += item
        elif kind == "calls":
            self.calls = item
        self.out.put((kind, item))

    def leave(self):
        """The agent hung up. It will ask again if it still wants an answer."""
        self.gone = True
        if self.ride:
            self.ride.close()


class Station:
    """Everything in progress: the apps at work, and the sessions they can pick up again."""

    def __init__(self, url):
        self.url, self.lock = url, threading.Lock()
        self.rides, self.held, self.kept, self.took = {}, {}, {}, {}
        self.checking = threading.Lock()

    def state(self):
        """The last readings, so a step does not wait for a check. The next check runs aside.
        A stop that has changed since fails its turn and the next one takes it."""
        s = router.state(stale=86400)
        here = s["machines"][-1]
        oldest = min(here["checked"], s["cloud"].get("checked", time.time()))
        here["checked"] = time.time()  # This machine is on, however old its readings are.
        if time.time() - oldest > 100 and self.checking.acquire(blocking=False):

            def check():
                try:
                    router.state()
                finally:
                    self.checking.release()

            threading.Thread(target=check, daemon=True).start()
        return s, oldest

    def waiting(self, turn):
        """The app that asked for the results in this request, if it is still there."""
        ids = [m.get("tool_call_id") for m in turn.talk if m["role"] == "tool"]
        with self.lock:
            ride = next((self.held[i] for i in reversed(ids) if i in self.held), None)
            if not ride or ride.over:
                return None
            if ride.matches(turn.talk):
                return ride
        # A repeated request, or one that lost its way. Start again from what it says.
        ride.close()
        return None

    def board(self, turn, stop):
        """Start a plan's app, in the session it already has for this conversation."""
        kept = None
        with self.lock:
            if turn.tools and turn.talk[-1]["role"] == "user" and not turn.said:
                # Taken out, because the session is about to say more than this.
                kept = self.kept.pop((json.dumps(stop), mark(turn.talk[:-1])), None)
            parked = sorted(
                (r for r in self.rides.values() if not r.over and not r.busy),
                key=lambda r: r.touched,
            )
        for old in parked[: max(0, len(parked) - PARKED + 1)]:
            old.close()
        chat, session = kept or (secrets.token_hex(12), "")
        prompt = text_of(turn.talk[-1].get("content")) if kept else written(turn.talk, turn.said)
        ride = Ride(stop, turn.tools, self.url + "/mcp/", chat, session)
        with self.lock:
            self.rides[ride.key] = ride
        command = [*router.AS_OWNER, "apps"] if config.HOSTED else config.python("apps")
        ride.start(command, turn.guide, prompt)
        return ride

    def follow(self, turn, ride):
        """Pass on one step from an app."""
        turn.ride = ride
        try:
            for kind, item in ride.step():
                turn.tell(kind, item)
        except Lost:
            ride.close()
            raise
        finally:
            with self.lock:
                self.rides = {k: r for k, r in self.rides.items() if not r.over or r is ride}
                self.held = {k: r for k, r in self.held.items() if not r.over}
                if turn.calls:
                    self.held.update({c["id"]: ride for c in turn.calls})
        if turn.calls:
            return
        if not turn.said.strip():
            raise Lost("no answer")
        if turn.tools:
            answer = dict(role="assistant", content=turn.said)
            with self.lock:
                self.kept[json.dumps(ride.stop), mark([*turn.talk, answer])] = (
                    ride.chat,
                    ride.session,
                )
                while len(self.kept) > 500:
                    self.kept.pop(next(iter(self.kept)))

    def attempt(self, turn, stop, s):
        """One stop's try at this step."""
        if stop["source"] != "subscription":
            model = stop["model"]
            if stop["source"] == "api":
                model = "backend:" + router.backend(stop, s["cloud"])["id"] + "/" + model
            text, calls = paid_step(model, turn.guide, turn.talk, turn.tools, turn.said)
            if text.strip():
                turn.tell("text", text)
            if calls:
                turn.tell("calls", calls)
            return
        if config.HOSTED and stop["machine"] in config.MACHINES:
            if turn.tools:
                raise router.StopFailed(router.TEXT_ONLY)
            whole = "\n\n".join(x for x in (turn.guide, written(turn.talk, turn.said)) if x)
            turn.tell("text", router.attempt(stop, s, whole))
            return
        for _ in range(2):
            try:
                return self.follow(turn, self.board(turn, stop))
            except Lost as e:
                # An app that has lost its session starts again from the conversation.
                if not e.gone:
                    raise router.refusal(str(e))
        raise router.StopFailed(router.SILENT)

    def answer(self, turn):
        """The next step, from whichever stop can take it."""
        ride = self.waiting(turn)
        if ride:
            ride.resume(turn.messages, turn.tools)
            try:
                self.follow(turn, ride)
                return self.note(turn, ride.stop, "carried on")
            except Lost as e:
                if turn.gone:
                    return
                s, _ = self.state()
                router.report(ride.stop, s, str(router.refusal(str(e))))
        s, checked = self.state()
        try:
            self.choose(turn, s)
        except router.RouterError:
            # Old readings may be all that ruled the stops out, so look again before giving up.
            if turn.tried or turn.gone or time.time() - checked < 60:
                raise
            self.choose(turn, router.state(True))

    def choose(self, turn, s):
        """Offer the step to the route's stops in order."""
        route = next((p for p in s["routes"] if p["id"] == turn.route), None)
        if not route:
            raise router.RouterError("There is no route with that name.")
        # The stop that began this request keeps it while it can.
        ids = [m.get("tool_call_id") for m in turn.talk if m["role"] == "tool"]
        with self.lock:
            mine = next((self.took[i] for i in reversed(ids) if i in self.took), None)
        if mine in route["doc"]["stops"]:
            others = [x for x in route["doc"]["stops"] if x != mine]
            route["doc"] = dict(route["doc"], stops=[mine, *others])

        def run(stop, s, _):
            turn.tried = True
            self.attempt(turn, stop, s)
            return "answered"

        found = router.dispatch(s, turn.route, "step", stopped=lambda: turn.gone, run=run)
        passed = [f"{x['stop']['provider']} {x['reason'].lower()}" for x in found["skipped"]]
        self.note(turn, found["stop"], "passed " + ", ".join(passed) if passed else "answered")
        if turn.calls:
            with self.lock:
                self.took.update({c["id"]: found["stop"] for c in turn.calls})
                while len(self.took) > 2000:
                    self.took.pop(next(iter(self.took)))

    def note(self, turn, stop, how):
        """Which stop took the step. Never what was said."""
        name = " ".join(filter(None, (stop["provider"], stop.get("machine"), stop["model"])))
        took = time.time() - turn.began
        print(f"{turn.route}: {name} {how}, {len(turn.calls)} calls, {took:.1f}s", flush=True)

    def work(self, turn):
        try:
            self.answer(turn)
            turn.out.put(("end", None))
        except router.RouterError as e:
            turn.out.put(("fail", str(e)))
        except Exception as e:
            print("step failed:", type(e).__name__, str(e)[:200], flush=True)
            turn.out.put(("fail", "Subway could not finish this step."))


def models():
    """The routes, as the models an agent can choose."""
    with web.store() as db:
        return [
            dict(id=p["id"], object="model", owned_by="subway", name=p["doc"]["name"], context_length=WINDOW)
            for p in web.saved(db)
        ]


def tokens(*things):
    """Close enough for the agent to know when a conversation is getting long."""
    return sum(len(json.dumps(x)) for x in things) // 4 + 1


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    station = None

    def log_message(self, *a):
        pass

    def allowed(self):
        """On a managed machine only Zo can reach the port. Here, only this computer's own
        programs can, and never a web page."""
        if config.HOSTED:
            return True
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("127.0.0.1", "localhost") and not self.headers.get("Origin")

    def reply(self, status, body=None):
        raw = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def refuse(self, status, text):
        # The body may be unread, so this connection cannot be used again.
        self.close_connection = True
        self.reply(status, dict(error=dict(message=text, type="subway_error")))

    def body(self):
        if self.headers.get("Transfer-Encoding", "").lower() != "chunked":
            size = int(self.headers.get("Content-Length") or 0)
            if size > LARGEST:
                raise ValueError()
            return json.loads(self.rfile.read(size))
        raw = b""
        while size := int(self.rfile.readline().split(b";")[0], 16):
            if len(raw) + size > LARGEST:
                raise ValueError()
            raw += self.rfile.read(size)
            self.rfile.readline()
        while self.rfile.readline().strip():
            pass
        return json.loads(raw)

    def do_GET(self):
        if not self.allowed():
            return self.refuse(403, "Not allowed.")
        if self.path.split("?")[0] == "/v1/models":
            return self.reply(200, dict(object="list", data=models()))
        # An app asks for a stream of notices here. There are none.
        self.refuse(405 if self.path.startswith("/mcp/") else 404, "There is nothing here.")

    def do_DELETE(self):
        self.reply(200)

    def do_POST(self):
        if not self.allowed():
            return self.refuse(403, "Not allowed.")
        path = self.path.split("?")[0]
        try:
            body = self.body()
            if path.startswith("/mcp/"):
                return self.tool(path.removeprefix("/mcp/"), body)
            if path != "/v1/chat/completions":
                return self.refuse(404, "There is nothing here.")
            turn = Turn(body)
            if not turn.talk:
                raise ValueError()
        except (ValueError, LookupError, TypeError, AttributeError):
            return self.refuse(400, "That request was not valid.")
        self.chat(turn, body)

    def tool(self, key, body):
        """A plan's app, looking for its tools or using one."""
        ride = self.station.rides.get(key)
        if not ride or ride.over:
            return self.reply(404)
        if "id" not in body:
            return self.reply(202)
        try:
            out = dict(result=ride.mcp(body["method"], body.get("params") or {}))
        except LookupError:
            out = dict(error=dict(code=-32601, message="Unsupported method."))
        try:
            self.reply(200, dict(jsonrpc="2.0", id=body["id"], **out))
        except OSError:
            self.close_connection = True

    def chat(self, turn, body):
        threading.Thread(target=self.station.work, args=(turn,), daemon=True).start()
        base = dict(
            id="chatcmpl-" + secrets.token_hex(8), created=int(time.time()), model=turn.route
        )
        stream, opened = body.get("stream"), False

        def write(raw):
            self.wfile.write(b"%x\r\n%s\r\n" % (len(raw), raw))
            self.wfile.flush()

        def event(item):
            write(b"data: " + json.dumps(item).encode() + b"\n\n")

        def send(delta, finish=None):
            choice = dict(index=0, delta=delta, finish_reason=finish)
            event(dict(base, object="chat.completion.chunk", choices=[choice]))

        def begin():
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            send(dict(role="assistant", content=""))

        def tool_calls():
            return [
                dict(
                    index=i,
                    id=c["id"],
                    type="function",
                    function=dict(name=c["name"], arguments=c["arguments"]),
                )
                for i, c in enumerate(turn.calls)
            ]

        try:
            while True:
                try:
                    kind, item = turn.out.get(timeout=PING)
                except queue.Empty:
                    kind, item = "ping", None
                if stream and not opened and kind != "fail":
                    opened = True
                    begin()
                if kind == "fail":
                    if not opened:
                        return self.refuse(503, item)
                    event(dict(error=dict(message=item, type="subway_error")))
                    # Without its last chunk the answer does not look finished.
                    self.close_connection = True
                    return
                if kind == "end":
                    break
                if stream and kind == "ping":
                    write(b": waiting\n\n")
                elif stream and kind == "text":
                    send(dict(content=item))
                elif stream and kind == "calls":
                    send(dict(tool_calls=tool_calls()))
            finish = "tool_calls" if turn.calls else "stop"
            read, wrote = tokens(turn.messages, turn.tools), tokens(turn.said, turn.calls)
            usage = dict(prompt_tokens=read, completion_tokens=wrote, total_tokens=read + wrote)
            if stream:
                send({}, finish)
                event(dict(base, object="chat.completion.chunk", choices=[], usage=usage))
                write(b"data: [DONE]\n\n")
                self.wfile.write(b"0\r\n\r\n")
                return
            said = dict(role="assistant", content=turn.said or None)
            if turn.calls:
                said["tool_calls"] = tool_calls()
            choice = dict(index=0, message=said, finish_reason=finish)
            self.reply(200, dict(base, object="chat.completion", choices=[choice], usage=usage))
        except OSError:
            self.close_connection = True
            turn.leave()


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, address):
        """An app that is stopped drops its connections. Nothing is wrong."""


def server(port=PORT):
    made = Server(("0.0.0.0" if config.HOSTED else "127.0.0.1", port), Handler)
    station = Station(f"http://127.0.0.1:{made.server_port}")
    made.RequestHandlerClass = type("Here", (Handler,), dict(station=station))
    return made


def main():
    with web.store():
        pass
    server().serve_forever()
