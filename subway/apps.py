"""Run a plan's own app on one request, as the user signed in to it.

Reads one job from stdin. Prints JSON lines: the app's session, what it says as it says
it, and how it ended. The app is stopped as soon as stdin closes, so it never keeps
working after Subway has moved on. Its only tools are the agent's, which Subway serves
to it: it cannot run commands or open files on this machine.
"""

import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess as sp
import sys
import threading
import time
import uuid

from subway import pool

HOME = Path.home()
CHATS = HOME / ".subway-chats"
KEEP = 30 * 86400
HOLD = 3600  # how long an app waits for the agent to run one tool
CLAUDE = '{"disableAllHooks":true,"autoMemoryEnabled":false}'
CODEX_OFF = (
    "apps",
    "plugins",
    "hooks",
    "computer_use",
    "shell_tool",
    "unified_exec",
    "image_generation",
    "view_image",
)
GEMINI = json.dumps(
    {
        "permissions": {
            "allow": ["mcp(*)"],
            "deny": [
                kind + "(*)"
                for kind in (
                    "command",
                    "read_file",
                    "write_file",
                    "read_url",
                    "execute_url",
                    "download_url",
                )
            ],
        }
    }
)
GONE = re.compile(
    r"no conversation found|(session|thread|conversation|rollout)[^\n]{0,80}not found"
    r"|no (saved |recorded )?(session|thread|rollout)",
    re.I,
)


def write(path, obj):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600)
    path.write_text(json.dumps(obj))


def claude(job, folder):
    config, guide = folder / "tools.json", folder / "guide.txt"
    write(config, {"mcpServers": {"zo": {"type": "http", "url": job["tools"]}}})
    guide.touch(mode=0o600)
    guide.write_text(job["guide"] or "You are a helpful assistant.")
    session = job["session"] or str(uuid.uuid4())
    cmd = ["-p", "--restricted", "--setting-sources", "", "--settings", CLAUDE]
    cmd += ["--tools", "", "--strict-mcp-config", "--mcp-config", str(config)]
    cmd += ["--allowedTools", "mcp__zo", "--permission-mode", "dontAsk"]
    cmd += ["--disable-slash-commands", "--system-prompt-file", str(guide)]
    cmd += ["--system-prompt-snapshot", "off"]
    cmd += ["--output-format", "stream-json", "--verbose", "--include-partial-messages"]
    cmd += ["--resume" if job["session"] else "--session-id", session]
    cmd += ["--model", job["model"]] if job["model"] else []
    return cmd, job["prompt"], session


def read_claude(event):
    if event["type"] == "stream_event":
        event = event["event"]
        if event["type"] == "content_block_start" and event["content_block"]["type"] == "text":
            yield {"say": event["content_block"].get("text") or "", "new": True}
        elif event.get("delta", {}).get("type") == "text_delta":
            yield {"say": event["delta"]["text"]}
    elif event["type"] == "result":
        yield {"error": str(event.get("result") or "failed")} if event.get("is_error") else {"done": True}


def codex(job, folder):
    cmd = ["exec"] + (["resume"] if job["session"] else [])
    cmd += ["--json", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"]
    for name in CODEX_OFF:
        cmd += ["--disable", name]
    guide, prompt = job["guide"], job["prompt"]
    if len(guide.encode()) > 100_000:
        # Linux does not pass an argument much longer than this.
        guide, prompt = "", guide + "\n\n" + prompt
    for setting in (
        'approval_policy="never"',
        'sandbox_mode="read-only"',
        "developer_instructions=" + json.dumps(guide),
        f"mcp_servers.zo.url={json.dumps(job['tools'])}",
        'mcp_servers.zo.default_tools_approval_mode="approve"',
        f"mcp_servers.zo.tool_timeout_sec={HOLD}",
    ):
        cmd += ["-c", setting]
    cmd += ["--model", job["model"]] if job["model"] else []
    cmd += [job["session"]] if job["session"] else ["--no-subagents"]
    return [*cmd, "-"], prompt, None


def read_codex(event):
    item = event.get("item") or {}
    if event["type"] == "item.completed" and item.get("type") == "agent_message":
        yield {"say": item["text"], "new": True}
    elif event["type"] == "turn.completed":
        yield {"done": True}
    elif event["type"] == "turn.failed":
        yield {"error": json.dumps(event.get("error") or "failed")}


def gemini(job, folder):
    plugin = folder / ".agents/plugins/zo"
    write(plugin / "plugin.json", {"name": "zo"})
    write(plugin / "mcp_config.json", {"mcpServers": {"zo": {"url": job["tools"]}}})
    cmd = ["--no-server", "--sandbox", "--disable-slash-commands", "--settings", GEMINI]
    cmd += ["--input-format", "stream-json", "--output-format", "stream-json", "--print="]
    cmd += ["--model", job["model"]] if job["model"] else []
    cmd += ["--conversation", job["session"]] if job["session"] else []
    said = "\n\n".join(x for x in (job["guide"], job["prompt"]) if x)
    return cmd, json.dumps({"event": "user", "message": {"content": said}}) + "\n", None


def read_gemini(event):
    if last := event.get("result"):
        if last["status"] == "SUCCESS":
            yield {"say": last["response"], "new": True}
            yield {"done": True}
        else:
            yield {"error": json.dumps(last)}


APPS = {
    "claude": (claude, read_claude),
    "codex": (codex, read_codex),
    "gemini": (gemini, read_gemini),
}
NAMED = re.compile(r'"(?:thread_id|conversation_id)":"([0-9a-f-]{36})"')


def tidy():
    """Drop chats nobody has used for a month, with each app's own copy."""
    for folder in CHATS.glob("*/*"):
        if folder.stat().st_mtime > time.time() - KEEP:
            continue
        note = folder / "session"
        session = note.read_text() if note.exists() else ""
        if re.fullmatch("[0-9a-f-]{36}", session):
            for root, shape in (
                (".claude/projects", f"*/{session}.jsonl"),
                (".codex/sessions", f"*/*/*/*{session}.jsonl"),
                (".gemini/antigravity-cli/conversations", f"{session}.db*"),
            ):
                for file in (HOME / root).glob(shape):
                    file.unlink(missing_ok=True)
            shutil.rmtree(
                HOME / ".gemini/antigravity-cli/brain" / session, ignore_errors=True
            )
        shutil.rmtree(folder, ignore_errors=True)


def main():
    job = json.loads(sys.stdin.readline())
    # An app finds a saved session by folder, so each chat keeps its own.
    folder = CHATS / job["app"] / job["chat"]
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.utime(folder)
    tidy()
    make, read = APPS[job["app"]]
    cmd, prompt, session = make(job, folder)
    env = {k: v for k, v in pool.ENV.items() if k in ("HOME", "USER", "LANG", "PATH")}
    env |= {"ENABLE_TOOL_SEARCH": "false", "MCP_TOOL_TIMEOUT": str(HOLD * 1000)}
    proc = sp.Popen(
        [pool.executable(job["app"]), *cmd],
        cwd=folder,
        env=env,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        text=True,
        start_new_session=True,
    )

    def watch():
        sys.stdin.read()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def tell(line):
        print(json.dumps(line), flush=True)

    def name(found):
        (folder / "session").write_text(found)
        tell({"session": found})

    threading.Thread(target=watch, daemon=True).start()
    problems = []
    drain = threading.Thread(target=lambda: problems.append(proc.stderr.read()))
    drain.start()
    if session:
        name(session)
    end, last = None, ""
    try:
        proc.stdin.write(prompt)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    for line in proc.stdout:
        last = line.strip() or last
        if not session and (found := NAMED.search(line)):
            session = found[1]
            name(session)
        try:
            for item in read(json.loads(line)):
                if "say" in item:
                    tell(item)
                else:
                    end = item
        except (ValueError, LookupError, TypeError, AttributeError):
            continue
    proc.wait()
    drain.join()
    if not end or "error" in end:
        error = "\n".join(("".join(problems)[-700:], (end or {}).get("error", last)[-700:]))
        end = {"error": error, "gone": bool(job["session"]) and bool(GONE.search(error))}
    tell(end)
