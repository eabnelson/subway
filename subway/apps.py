"""Run one turn of a subscription's own app, as the user signed in to it.

Reads one job from stdin. Prints a JSON line naming the app's session, then one
with its answer. The app is stopped as soon as stdin closes, so it never keeps
working after Subway has moved the job on. Its only tools are the ones Subway
serves for this turn: it cannot run commands or open files on this machine.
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

HOME = Path.home()
CHATS = HOME / ".subway-chats"
KEEP = 30 * 86400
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
    config = folder / "tools.json"
    write(config, {"mcpServers": {"zo": {"type": "http", "url": job["tools"]}}})
    session = job["session"] or str(uuid.uuid4())
    cmd = [
        "claude",
        "-p",
        "--restricted",
        "--setting-sources",
        "",
        "--settings",
        CLAUDE,
        "--tools",
        "",
        "--strict-mcp-config",
        "--mcp-config",
        str(config),
        "--allowedTools",
        "mcp__zo",
        "--permission-mode",
        "dontAsk",
        "--disable-slash-commands",
        "--output-format",
        "json",
        "--resume" if job["session"] else "--session-id",
        session,
    ]
    if job["model"]:
        cmd += ["--model", job["model"]]
    yield cmd, job["prompt"], session

    def read(out):
        reply = json.loads(out)
        return "" if reply.get("is_error") else reply.get("result", "")

    yield read


def codex(job, folder):
    cmd = ["codex", "exec"]
    if job["session"]:
        cmd.append("resume")
    cmd += ["--json", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"]
    for name in CODEX_OFF:
        cmd += ["--disable", name]
    for setting in (
        'approval_policy="never"',
        'sandbox_mode="read-only"',
        f"mcp_servers.zo.url={json.dumps(job['tools'])}",
        'mcp_servers.zo.default_tools_approval_mode="approve"',
        "mcp_servers.zo.tool_timeout_sec=170",
    ):
        cmd += ["-c", setting]
    if job["model"]:
        cmd += ["--model", job["model"]]
    if job["session"]:
        cmd.append(job["session"])
    else:
        cmd.append("--no-subagents")
    yield cmd + ["-"], job["prompt"], None

    def read(out):
        said, done = "", False
        for line in out.splitlines():
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            item = event.get("item") or {}
            if event["type"] == "item.completed" and item.get("type") == "agent_message":
                said = item["text"]
            done = done or event["type"] == "turn.completed"
        return said if done else ""

    yield read


def gemini(job, folder):
    plugin = folder / ".agents/plugins/zo"
    write(plugin / "plugin.json", {"name": "zo"})
    write(plugin / "mcp_config.json", {"mcpServers": {"zo": {"url": job["tools"]}}})
    cmd = [
        "agy",
        "--no-server",
        "--sandbox",
        "--disable-slash-commands",
        "--settings",
        GEMINI,
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--print=",
    ]
    if job["model"]:
        cmd += ["--model", job["model"]]
    if job["session"]:
        cmd += ["--conversation", job["session"]]
    prompt = json.dumps({"event": "user", "message": {"content": job["prompt"]}})
    yield cmd, prompt + "\n", None

    def read(out):
        for line in reversed(out.splitlines()):
            if line.startswith("{") and "result" in (event := json.loads(line)):
                last = event["result"]
                return last["response"] if last["status"] == "SUCCESS" else ""
        return ""

    yield read


APPS = {"claude": claude, "codex": codex, "gemini": gemini}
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
    make = APPS[job["app"]](job, folder)
    cmd, prompt, session = next(make)
    read = next(make)
    env = {
        "HOME": str(HOME),
        "USER": HOME.name,
        "LANG": "C.UTF-8",
        "PATH": f"{HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin",
        "ENABLE_TOOL_SEARCH": "false",
        "MCP_TOOL_TIMEOUT": "170000",
    }
    cmd[0] = str(HOME / ".local/bin" / cmd[0])
    proc = sp.Popen(
        cmd,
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

    def name(found):
        (folder / "session").write_text(found)
        print(json.dumps({"session": found}), flush=True)

    threading.Thread(target=watch, daemon=True).start()
    problems = []
    drain = threading.Thread(target=lambda: problems.append(proc.stderr.read()))
    drain.start()
    if session:
        name(session)
    out = []
    try:
        proc.stdin.write(prompt)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    for line in proc.stdout:
        out.append(line)
        if not session and (found := NAMED.search(line)):
            session = found[1]
            name(session)
    proc.wait()
    drain.join()
    out, err = "".join(out), "".join(problems)
    try:
        text = read(out).strip()
    except (ValueError, LookupError):
        text = ""
    if text:
        print(json.dumps({"text": text}), flush=True)
    else:
        last = (out.strip().splitlines() or [""])[-1]
        error = err[-700:] + "\n" + last[-700:]
        gone = bool(job["session"]) and bool(GONE.search(error))
        print(json.dumps({"text": "", "error": error, "gone": gone}), flush=True)

