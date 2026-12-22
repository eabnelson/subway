"""Subway as an Agent backend: the Agent Client Protocol service Zo connects to."""

import functools
import json
import re
import threading
import time
import uuid
from urllib.parse import parse_qs

from subway import __version__, config, handover, router, web, zo
from subway.zo_mcp import ZoTools

channels = {}
mutex = threading.Lock()
RUNNER = ["/usr/bin/sudo", "-n", "-u", "subway", "/opt/subway/bin/subway", "apps"]
BY_HAND = (
    '\n\nAnswer with one JSON object and nothing else: {"action": "tool" or "reply", '
    '"tool": "", "arguments": "", "text": ""}. Write arguments as a JSON object in a string.'
)
unshaped = set()
NAMES = {"codex": "Codex", "claude": "Claude", "gemini": "Gemini"}


@functools.cache
def desk():
    """The record of every chat, and the only door to Zo's tools."""
    record = handover.Record(config.data() / "record.db")
    return record, handover.Door(record)


def session_table(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, route TEXT, stop TEXT, updated REAL)"
    )


def stop_name(r, s):
    if r["source"] == "subscription":
        return NAMES[r["provider"]] + " on " + r["machine"]
    if r["source"] == "zo":
        return r["model"] + " on Zo"
    found = router.backend(r, s["cloud"])
    return (found["name"] if found else "API") + " API"


def loose(text):
    """Read a step from a model that was only asked for JSON."""
    try:
        step, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
        args = step.get("arguments") or ""
        return dict(
            action="tool" if step["action"] == "tool" else "reply",
            tool=str(step.get("tool") or ""),
            arguments=args if isinstance(args, str) else json.dumps(args),
            text=str(step.get("text") or ""),
        )
    except (ValueError, LookupError, AttributeError):
        return None


def generate(model, guide, messages, shape):
    """One step from an API key or Zo model."""
    by_hand = model in unshaped
    ask = dict(
        workspace_id=config.WORKSPACE,
        model=model,
        instructions=guide + BY_HAND if by_hand else guide,
        messages=messages,
    )
    if not by_hand:
        ask["output"] = shape

    def read(answer):
        return loose(answer["text"]) if by_hand else answer["output"]

    try:
        try:
            return read(zo.invoke("model.generate_text", ask))
        except RuntimeError as e:
            if "execution_deadline_exceeded" not in str(e):
                raise
        # A long answer outlives a direct call, so let it finish in the background.
        run = zo.invoke("model.generate_text", dict(ask, mode="background"))
        for _ in range(180):
            time.sleep(5)
            found = zo.invoke(
                "model.get_run", dict(workspace_id=config.WORKSPACE, run_id=run["run_id"])
            )
            if found["status"] not in ("queued", "running"):
                return read(found["result"])
    except Exception as e:
        print("model step failed:", type(e).__name__, str(e)[:120], flush=True)
        if "provider_failure" in str(e) and not by_hand:
            # Some models cannot keep to a schema, but can write the same JSON.
            unshaped.add(model)
            return generate(model, guide, messages, shape)


def board(r, s):
    """The way this stop uses tools."""
    if r["source"] == "subscription":
        machine = next(m for m in s["machines"] if m["name"] == r["machine"])
        if machine["kind"] != "Managed":
            raise router.StopFailed(router.TEXT_ONLY)
        return handover.App(r["provider"], r["model"], RUNNER)
    model = r["model"]
    if r["source"] == "api":
        model = "backend:" + router.backend(r, s["cloud"])["id"] + "/" + model
    return handover.Loop(r["source"], model, generate)


def options(selected=None):
    with web.store() as db:
        docs = web.saved(db)
    choices = [dict(value=p["id"], name=p["doc"]["name"]) for p in docs]
    if not choices:
        return []
    return [
        dict(
            id="model",
            type="select",
            category="model",
            name="Route",
            currentValue=selected or choices[0]["value"],
            options=choices,
        )
    ]


class Channel:
    def __init__(self):
        self.cv = threading.Condition()
        self.events = []
        self.closed = False
        self.last = time.monotonic()
        self.session = None
        self.tools = None
        self.zo = None
        self.trip = None
        self.route = None
        self.stop = None
        self.running = False
        self.seen = set()
        self.cancelled = False

    def send(self, **packet):
        with self.cv:
            self.events.append(json.dumps(dict(jsonrpc="2.0", **packet)))
            self.cv.notify_all()

    def say(self, kind, text):
        self.send(
            method="session/update",
            params={
                "sessionId": self.session,
                "update": {
                    "sessionUpdate": kind,
                    "content": {"type": "text", "text": text},
                },
            },
        )

    def notify(self, item, name, status, args=None):
        """Show each tool call in the Zo chat as it happens."""
        first = status == "in_progress"
        update = dict(
            sessionUpdate="tool_call" if first else "tool_call_update",
            toolCallId=str(item),
            title=name.replace("--", "."),
            status=status,
        )
        if first:
            update["rawInput"] = args
        self.send(
            method="session/update", params={"sessionId": self.session, "update": update}
        )

    def save(self):
        """Keep the chat's route on disk. What was said and done is in the record."""
        now = time.time()
        with web.store() as db:
            session_table(db)
            db.execute("DELETE FROM sessions WHERE updated<?", (now - handover.KEEP,))
            db.execute(
                "INSERT OR REPLACE INTO sessions VALUES(?,?,?,?)",
                (
                    self.session,
                    self.route,
                    json.dumps(self.stop),
                    now,
                ),
            )
        desk()[0].forget(now - handover.KEEP)

    def load(self, key):
        with web.store() as db:
            session_table(db)
            row = db.execute(
                "SELECT route,stop FROM sessions WHERE id=?", (key,)
            ).fetchone()
        if not row:
            return False
        self.session, self.route = key, row[0]
        self.stop = json.loads(row[1])
        return True

    def close(self):
        with self.cv:
            self.closed = True
            self.cancel()
            self.cv.notify_all()

    def cancel(self):
        self.cancelled = True
        if self.trip:
            self.trip.cancel()

    def ride(self, r, s, prompt):
        try:
            return self.trip.ride(board(r, s))
        except handover.StopLost as e:
            raise router.refusal(str(e)) if r["source"] == "subscription" else (
                router.StopFailed(router.SILENT)
            )

    def prompt(self, i, parts):
        try:
            if not parts or any(x.get("type") != "text" for x in parts):
                raise ValueError()
            prompt = "\n".join(x["text"] for x in parts)
            command = next(
                (
                    line.strip()
                    for line in prompt.splitlines()
                    if line.strip() in ("/tools", "/models")
                ),
                None,
            )
            if command:
                answer = (
                    self.tools.run(command)
                    if self.tools
                    else "No Zo tool connection for this session."
                )
                self.say("agent_message_chunk", answer)
                self.send(id=i, result={"stopReason": "end_turn"})
                return
            if not self.zo:
                raise router.RouterError("No Zo tool connection for this session.")
            self.trip = handover.Trip(
                *desk(), self.zo, self.session, prompt, self.notify
            )
            s = router.state()
            result = router.dispatch(
                s,
                self.route,
                prompt,
                stopped=lambda: self.cancelled,
                run=self.ride,
            )
            if not self.cancelled:
                stop = result["stop"]
                if self.stop and self.stop != stop:
                    why = next(
                        (
                            x["reason"].lower()
                            for x in result["skipped"]
                            if x["stop"] == self.stop
                        ),
                        None,
                    )
                    self.say(
                        "agent_thought_chunk",
                        (f"{stop_name(self.stop, s)}: {why}. " if why else "")
                        + f"Continuing with {stop_name(stop, s)}.",
                    )
                self.stop = stop
                self.save()
                self.say("agent_message_chunk", result["text"])
            self.send(
                id=i,
                result={"stopReason": "cancelled" if self.cancelled else "end_turn"},
            )
        except Exception as e:
            if self.trip:
                self.trip.note(
                    "The user stopped this request."
                    if self.cancelled
                    else "This request ended without a reply."
                )
            if self.cancelled:
                self.send(id=i, result={"stopReason": "cancelled"})
            else:
                self.send(
                    id=i,
                    error=dict(
                        code=-32603,
                        message=str(e)
                        if isinstance(e, router.RouterError)
                        else "Subway could not finish this turn.",
                    ),
                )
        finally:
            with self.cv:
                self.running, self.trip = False, None

    def receive(self, req):
        method = req["method"]
        params = req.get("params") or {}
        i = req.get("id")
        with self.cv:
            self.last = time.monotonic()
            if method == "session/cancel":
                self.cancel()
                return
            if i is None or i in self.seen:
                return
            self.seen.add(i)
            if method == "initialize":
                result = dict(
                    protocolVersion=1,
                    agentInfo=dict(name="Subway", version=__version__),
                    agentCapabilities=dict(
                        loadSession=False,
                        promptCapabilities={},
                        sessionCapabilities={"resume": {}},
                        mcpCapabilities={"http": True},
                    ),
                    authMethods=[],
                )
            elif method in ("session/new", "session/resume") and self.session is None:
                servers = params.get("mcpServers", [])
                if servers:
                    try:
                        if len(servers) != 1:
                            raise ValueError()
                        self.tools = ZoTools(servers[0])
                        self.zo = handover.Zo(self.tools, f"{config.WORKSPACE_NAME} ({config.WORKSPACE})")
                    except Exception:
                        return self.send(
                            id=i,
                            error=dict(
                                code=-32602,
                                message="Only this workspace's Zo MCP server is supported.",
                            ),
                        )
                opts = options()
                if not opts:
                    return self.send(
                        id=i,
                        error=dict(
                            code=-32603, message="Create a route in Subway first."
                        ),
                    )
                if method == "session/resume":
                    if not self.load(str(params.get("sessionId"))):
                        return self.send(
                            id=i,
                            error=dict(code=-32002, message="Session unavailable."),
                        )
                    if self.route not in {x["value"] for x in opts[0]["options"]}:
                        self.route = opts[0]["currentValue"]
                    result = dict(configOptions=options(self.route))
                else:
                    self.session = uuid.uuid4().hex
                    self.route = opts[0]["currentValue"]
                    self.save()
                    result = dict(sessionId=self.session, configOptions=opts)
            elif not self.session or params.get("sessionId") != self.session:
                return self.send(
                    id=i, error=dict(code=-32002, message="Session unavailable.")
                )
            elif self.running:
                return self.send(
                    id=i, error=dict(code=-32603, message="Turn in progress.")
                )
            elif method in ("session/set_config_option", "session/set_model"):
                value = params.get("value", params.get("modelId"))
                if params.get("configId", "model") != "model" or not any(
                    x["value"] == value for x in options()[0]["options"]
                ):
                    return self.send(
                        id=i, error=dict(code=-32602, message="Unknown route.")
                    )
                # The conversation carries over. Only the list of stops changes.
                self.route = value
                self.save()
                result = {"configOptions": options(value)}
            elif method == "session/prompt":
                self.running = True
                self.cancelled = False
                threading.Thread(
                    target=self.prompt, args=(i, params.get("prompt")), daemon=True
                ).start()
                return
            else:
                return self.send(
                    id=i, error=dict(code=-32601, message="Unsupported method.")
                )
            self.send(id=i, result=result)


def stream(c, cursor):
    yield b": connected\n\n"
    while True:
        with c.cv:
            if cursor == len(c.events) and not c.closed:
                c.cv.wait(10)
            if c.closed:
                return
            frames = c.events[cursor:]
        if not frames:
            yield b": live\n\n"
        for frame in frames:
            cursor += 1
            yield f"id: {cursor}\ndata: {frame}\n\n".encode()


def manager(env, start):
    def reply(status, body=None):
        start(
            status,
            [("Content-Type", "application/json"), ("Cache-Control", "no-store")],
        )
        return [json.dumps(body).encode() if body is not None else b""]

    if env.get("HTTP_ORIGIN") or env.get("HTTP_X_ZO_VISITOR_USER_ID"):
        return reply("403 Forbidden")
    method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
    if method == "GET":
        if path == "/v1/health":
            return reply("200 OK", dict(name="Subway", version=__version__))
        if path == "/v1/agents":
            return reply(
                "200 OK",
                dict(
                    agents=[
                        dict(
                            id="subway",
                            installed=True,
                            version=__version__,
                            configOptions=options(),
                        )
                    ]
                ),
            )
    match = re.fullmatch("/v1/acp/([a-zA-Z0-9_-]{1,160})", path)
    if not match:
        return reply("404 Not Found")
    key = match.group(1)
    if method == "POST":
        raw = env["wsgi.input"].read(524289)
        if len(raw) > 524288:
            return reply("413 Too Large")
        try:
            req = json.loads(raw)
        except ValueError:
            return reply("400 Bad Request")
        if not isinstance(req, dict) or req.get("jsonrpc") != "2.0":
            return reply("400 Bad Request")
    with mutex:
        for k, c in list(channels.items()):
            if time.monotonic() - c.last > 1800 and not c.running:
                channels.pop(k).close()
        if method == "POST" and req.get("method") == "initialize":
            if (
                parse_qs(env["QUERY_STRING"]).get("agent") != ["subway"]
                or key in channels
            ):
                return reply("400 Bad Request")
            if len(channels) >= 24:
                return reply("503 Busy")
            channels[key] = Channel()
        c = channels.get(key)
        if not c:
            return reply("404 Not Found")
        if method == "DELETE":
            channels.pop(key).close()
            return reply("204 No Content")
    if method == "POST":
        c.receive(req)
        return reply("202 Accepted")
    if method != "GET":
        return reply("405 Method Not Allowed")
    cursor = int(env.get("HTTP_LAST_EVENT_ID", "0"))
    if cursor < 0 or cursor > len(c.events):
        return reply("400 Bad Request")
    start(
        "200 OK", [("Content-Type", "text/event-stream"), ("Cache-Control", "no-cache")]
    )
    return stream(c, cursor)
