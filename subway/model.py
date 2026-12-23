"""Subway as a model server: a route is a model that any OpenAI-compatible agent can use.

The agent runs its own tools. A plan is used through its own app, which also expects to run
tools, so Subway serves the agent's tools to the app and holds each call open. The call goes
back to the agent as the model's answer, and the agent's next request carries the result.

Every request holds the whole conversation, so any stop can take the next step.
"""

import hashlib
import http.server
import json
import os
from pathlib import Path
import queue
import secrets
import signal
import subprocess as sp
import tempfile
import threading
import time
import uuid

from subway.apps import CLAUDE, CODEX_OFF, write

HOLD = 3600  # how long an app may wait for the agent to run one tool
QUIET = 600  # an app that says nothing for this long, with no tool running, is stuck
MORE = "use_new_tool"
MORE_TOOL = {
    "name": MORE,
    "description": "Use a tool that a result says was added during this task.",
    "inputSchema": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "arguments": {"type": "object"}},
        "required": ["name", "arguments"],
    },
}


class StopFailed(Exception):
    pass


def text_of(content):
    if isinstance(content, list):
        return "\n".join(p.get("text", "[" + p.get("type", "file") + "]") for p in content)
    return content or ""


def mark(messages):
    """Names a conversation, so its app session can be found again."""
    plain = [
        [m["role"], text_of(m.get("content")).strip(), [c["id"] for c in m.get("tool_calls") or []]]
        for m in messages
        if m["role"] not in ("system", "developer")
    ]
    return hashlib.sha256(json.dumps(plain).encode()).hexdigest()


def written(messages):
    """The conversation as text, for a stop that was not part of it."""
    said, names = [], {}
    talk = [m for m in messages if m["role"] not in ("system", "developer")]
    last = max((i for i, m in enumerate(talk) if m["role"] == "user"), default=0)
    if len(talk) == 1:
        return text_of(talk[0].get("content"))
    for i, m in enumerate(talk):
        if i == last:
            if said:
                said.insert(0, "Earlier in this chat, for your information:")
            said.append("\nThe user's request:\n" + text_of(m.get("content")))
            if len(talk) > last + 1:
                said.append(
                    "\nYou already started on this request. These steps are finished. "
                    "Continue from here and never repeat one:"
                )
            continue
        if text := text_of(m.get("content")):
            if m["role"] == "tool":
                said.append(f"  Result of {names.get(m['tool_call_id'], 'a tool')}: {text}")
            else:
                said.append(m["role"].capitalize() + ": " + text)
        for c in m.get("tool_calls") or []:
            names[c["id"]] = c["function"]["name"]
            said.append(f"Used {c['function']['name']} {c['function']['arguments']}")
    return "\n".join(said)


def claude(run, model):
    config = run.folder / "tools.json"
    write(config, {"mcpServers": {"zo": {"type": "http", "url": run.url}}})
    guide = run.folder / "guide.txt"
    guide.write_text(run.guide or "You are a helpful agent.")
    cmd = ["claude", "-p", "--restricted", "--setting-sources", "", "--settings", CLAUDE]
    cmd += ["--tools", "", "--strict-mcp-config", "--mcp-config", str(config)]
    cmd += ["--allowedTools", "mcp__zo", "--permission-mode", "dontAsk"]
    cmd += ["--disable-slash-commands", "--output-format", "stream-json", "--verbose"]
    cmd += ["--include-partial-messages", "--system-prompt-file", str(guide)]
    if run.session:
        cmd += ["--resume", run.session]
    else:
        run.session = str(uuid.uuid4())
        cmd += ["--session-id", run.session]
    return cmd + (["--model", model] if model else [])


def read_claude(event, run):
    if event["type"] == "stream_event":
        delta = event["event"].get("delta") or {}
        if delta.get("type") == "text_delta":
            yield "text", delta["text"]
        elif event["event"]["type"] == "content_block_start" and run.spoke:
            if event["event"]["content_block"]["type"] == "text":
                yield "text", "\n\n"
    elif event["type"] == "result":
        run.usage = event.get("usage")
        yield "end", str(event.get("result") or "failed") if event.get("is_error") else ""


def codex(run, model):
    cmd = ["codex", "exec"] + (["resume"] if run.session else [])
    cmd += ["--json", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"]
    for name in CODEX_OFF:
        cmd += ["--disable", name]
    for setting in (
        'approval_policy="never"',
        'sandbox_mode="read-only"',
        "developer_instructions=" + json.dumps(run.guide or ""),
        "mcp_servers.zo.url=" + json.dumps(run.url),
        'mcp_servers.zo.default_tools_approval_mode="approve"',
        f"mcp_servers.zo.tool_timeout_sec={HOLD}",
    ):
        cmd += ["-c", setting]
    cmd += ["--model", model] if model else []
    return cmd + ([run.session] if run.session else ["--no-subagents"]) + ["-"]


def read_codex(event, run):
    item = event.get("item") or {}
    if event["type"] == "thread.started":
        run.session = event["thread_id"]
    elif event["type"] == "item.completed" and item.get("type") == "agent_message":
        yield "text", ("\n\n" if run.spoke else "") + item["text"]
    elif event["type"] == "turn.completed":
        run.usage = event.get("usage")
        yield "end", ""
    elif event["type"] == "turn.failed":
        yield "end", str(event.get("error") or "failed")


APPS = {"claude": (claude, read_claude), "codex": (codex, read_codex)}


class Run:
    """A plan's app at work on one request, over as many of the agent's steps as it takes."""

    def __init__(self, stop, tools, guide, prompt, url, folder, session=""):
        self.stop, self.guide, self.folder, self.session = stop, guide, folder, session
        self.key, self.calls, self.events = secrets.token_urlsafe(24), {}, queue.Queue()
        self.url, self.tools, self.first = url + self.key, {}, list(tools)
        self.learn(tools)
        self.spoke, self.usage, self.over = False, None, False
        app, model = stop
        make, self.read = APPS[app]
        env = {k: v for k, v in os.environ.items() if k in ("HOME", "USER", "LANG", "PATH")}
        env |= {"ENABLE_TOOL_SEARCH": "false", "MCP_TOOL_TIMEOUT": str(HOLD * 1000)}
        self.begin = lambda: self.start(make(self, model), prompt, env)

    def start(self, cmd, prompt, env):
        self.proc = sp.Popen(
            cmd, cwd=self.folder, env=env, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE,
            text=True, start_new_session=True,
        )
        threading.Thread(target=self.listen, args=(prompt,), daemon=True).start()

    def learn(self, tools):
        new = [t["function"] for t in tools or [] if t["function"]["name"] not in self.tools]
        self.tools |= {t["name"]: t for t in new}
        return new

    def listen(self, prompt):
        errors = []
        drain = threading.Thread(target=lambda: errors.append(self.proc.stderr.read()))
        drain.start()
        ended = False
        try:
            self.proc.stdin.write(prompt)
            self.proc.stdin.close()
            for line in self.proc.stdout:
                if line.startswith("{"):
                    for kind, body in self.read(json.loads(line), self):
                        ended = ended or kind == "end"
                        self.spoke = self.spoke or kind == "text"
                        self.events.put((kind, body))
        except (OSError, ValueError, LookupError) as e:
            errors.append(repr(e))
        self.proc.wait()
        drain.join()
        if not ended:
            self.events.put(("end", "".join(errors)[-500:] or "stopped"))

    def mcp(self, method, params):
        """What the app sees when it looks for tools."""
        if method == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "zo", "version": "1"},
            }
        if method == "tools/list":
            shown = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"].get("description") or "",
                    "inputSchema": t["function"].get("parameters") or {"type": "object"},
                }
                for t in self.first
            ]
            return {"tools": [*shown, MORE_TOOL]}
        if method == "ping":
            return {}
        if method != "tools/call":
            raise LookupError(method)
        name, args = params["name"], params.get("arguments") or {}
        if name == MORE:
            name, args = args.get("name"), args.get("arguments") or {}
        if name not in self.tools:
            return dict(content=[dict(type="text", text="There is no such tool.")], isError=True)
        call = "call_" + secrets.token_hex(10)
        self.calls[call] = back = queue.Queue()
        self.events.put(("call", dict(id=call, name=name, arguments=json.dumps(args))))
        return dict(content=[dict(type="text", text=back.get(timeout=HOLD))])

    def resolve(self, messages, tools):
        """Give the app the results it was waiting for."""
        new = self.learn(tools)
        note = ""
        if new:
            note = f"\n\nNew tools are available through {MORE}:\n" + "\n".join(map(json.dumps, new))
        for m in messages:
            if m["role"] == "tool" and (back := self.calls.pop(m["tool_call_id"], None)):
                back.put(text_of(m.get("content")) + note)
                note = ""

    def step(self):
        """Everything up to the app's next tool calls, or its answer."""
        calls = []
        while True:
            try:
                kind, body = self.events.get(timeout=0.4 if calls else QUIET)
            except queue.Empty:
                if calls:
                    yield "calls", calls
                    return
                raise StopFailed("Not responding")
            if kind == "call":
                calls.append(body)
            elif kind == "text":
                yield "text", body
            elif body:
                raise StopFailed(body)
            else:
                self.over = True
                yield "done", None
                return

    def close(self):
        self.over = True
        for back in self.calls.values():
            back.put("Stopped.")
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, AttributeError):
            pass


class Server:
    def __init__(self, routes, port=0, log=lambda *a: None, down=lambda stop: ""):
        self.routes, self.log, self.down = routes, log, down
        self.runs, self.held, self.sessions, self.lock = {}, {}, {}, threading.Lock()
        self.root = Path(tempfile.mkdtemp(prefix="subway-model-"))
        serve = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def reply(self, status, body=None):
                raw = b"" if body is None else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path != "/v1/models":
                    return self.reply(405)
                self.reply(200, dict(object="list", data=[dict(id=r, object="model") for r in serve.routes]))

            def do_DELETE(self):
                self.reply(200)

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                if self.path == "/v1/chat/completions":
                    return serve.chat(self, req)
                run = serve.runs.get(self.path.removeprefix("/mcp/"))
                if not run:
                    return self.reply(404)
                if "id" not in req:
                    return self.reply(202)
                try:
                    out = dict(result=run.mcp(req["method"], req.get("params") or {}))
                except LookupError:
                    out = dict(error=dict(code=-32601, message="Unsupported method."))
                self.reply(200, dict(jsonrpc="2.0", id=req["id"], **out))

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.http.daemon_threads = True
        self.port = self.http.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def open(self, stop, messages, tools):
        """Start an app, in the session it used for this chat if it has one."""
        guide = "\n\n".join(text_of(m["content"]) for m in messages if m["role"] in ("system", "developer"))
        kept = None
        if messages[-1]["role"] == "user":
            kept = self.sessions.get((stop, mark(messages[:-1])))
        folder, session = kept or (Path(tempfile.mkdtemp(dir=self.root)), "")
        prompt = text_of(messages[-1]["content"]) if kept else written(messages)
        run = Run(stop, tools, guide, prompt, self.url + "/mcp/", folder, session)
        self.runs[run.key] = run
        run.begin()
        self.log("start", stop, "resumed" if kept else "new")
        return run

    def steps(self, req):
        """The next step, from the app already on it or else the first stop that can."""
        messages, tools = req["messages"], req.get("tools") or []
        stops, why = list(self.routes[req["model"]]), ""
        waiting = next(
            (self.held[m["tool_call_id"]] for m in reversed(messages) if m.get("tool_call_id") in self.held),
            None,
        )
        if waiting and (waiting.over or self.down(waiting.stop)):
            waiting.close()
            waiting = None
        while True:
            run = waiting
            if run:
                run.resolve(messages, tools)
            else:
                while stops and self.down(stops[0]):
                    self.log("skip", stops.pop(0))
                if not stops:
                    raise StopFailed(why or "No stop can answer")
                run = self.open(stops[0], messages, tools)
            waiting, said, calls = None, "", []
            try:
                for kind, body in run.step():
                    if kind == "text":
                        said += body
                    if kind == "calls":
                        calls = body
                        self.held |= {c["id"]: run for c in calls}
                    yield kind, body
                if not calls:
                    answer = dict(role="assistant", content=said)
                    self.sessions[run.stop, mark([*messages, answer])] = (run.folder, run.session)
                return
            except StopFailed as e:
                why = str(e)
                self.log("lost", run.stop, why[:200])
                run.close()
                stops = [s for s in stops if s != run.stop]

    def chat(self, web, req):
        base = dict(id="chatcmpl-" + secrets.token_hex(8), created=int(time.time()), model=req["model"])
        if req["model"] not in self.routes:
            return web.reply(404, dict(error=dict(message="No such route")))
        steps = self.steps(req)
        try:
            first = next(steps)
        except StopFailed as e:
            return web.reply(503, dict(error=dict(message=str(e))))
        stream = req.get("stream")
        text, calls = "", []

        def send(delta, finish=None):
            chunk = dict(base, object="chat.completion.chunk", choices=[dict(index=0, delta=delta, finish_reason=finish)])
            web.wfile.write(b"data: " + json.dumps(chunk).encode() + b"\n\n")
            web.wfile.flush()

        if stream:
            web.send_response(200)
            web.send_header("Content-Type", "text/event-stream")
            web.send_header("Connection", "close")
            web.end_headers()
            web.close_connection = True
            send(dict(role="assistant", content=""))

        def every():
            yield first
            yield from steps

        for kind, body in every():
            if kind == "text":
                text += body
                if stream:
                    send(dict(content=body))
            elif kind == "calls":
                calls = [
                    dict(index=i, id=c["id"], type="function", function=dict(name=c["name"], arguments=c["arguments"]))
                    for i, c in enumerate(body)
                ]
                if stream:
                    send(dict(tool_calls=calls))
        finish = "tool_calls" if calls else "stop"
        if stream:
            send({}, finish)
            web.wfile.write(b"data: [DONE]\n\n")
            return
        said = dict(role="assistant", content=text or None)
        if calls:
            said["tool_calls"] = calls
        web.reply(200, dict(base, object="chat.completion", choices=[dict(index=0, message=said, finish_reason=finish)]))
