"""The subscriptions signed in on this machine, read through each plan's own app.

Subway asks the installed Codex, Claude Code and Antigravity apps who is signed in,
what is left and which models they offer. It never opens their credential files.
"""

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

from subway import config

UTC = dt.timezone.utc
BINS = {"codex": "codex", "claude": "claude", "gemini": "agy"}
LOGIN = {
    "codex": ["login"],
    "claude": ["auth", "login", "--claudeai"],
    "gemini": ["login"],
}
INSTALL = {
    "codex": "https://developers.openai.com/codex/cli/",
    "claude": "https://code.claude.com/docs/en/quickstart",
    "gemini": "https://antigravity.google/docs/cli/getting-started/",
}
INSTALLERS = {
    "codex": ("/bin/sh", "https://chatgpt.com/codex/install.sh"),
    "claude": ("/bin/bash", "https://claude.ai/install.sh"),
    "gemini": ("/bin/bash", "https://antigravity.google/cli/install.sh"),
}
MODEL_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,100}")
# Don't let a key in the shell quietly take precedence over an interactive login.
OMIT = {
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "CODEX_API_KEY",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CODEX_ACCESS_TOKEN",
}
ENV = {k: v for k, v in os.environ.items() if k not in OMIT}
ENV["PATH"] = os.pathsep.join(
    [
        str(Path.home() / ".local/bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        ENV.get("PATH", os.defpath),
    ]
)


MACS = {
    "MacBook Pro",
    "MacBook Air",
    "MacBook",
    "Mac mini",
    "Mac Studio",
    "iMac",
    "Mac Pro",
}


class CheckError(Exception):
    def __init__(self, message, state="retry"):
        super().__init__(message)
        self.state = state


def executable(key):
    path = shutil.which(BINS[key], path=ENV["PATH"])
    if not path:
        raise CheckError("CLI missing", "install")
    return path


def run(key, args, cwd, optional=False):
    result = sp.run(
        [executable(key), *args],
        cwd=cwd,
        stdin=sp.DEVNULL,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
        text=True,
        timeout=20,
        check=False,
        env=dict(ENV, TZ="UTC", NO_COLOR="1", LC_ALL="C"),
    )
    if result.returncode and not optional:
        raise CheckError("Check failed")
    return result


def window(label, remaining, reset=None, group="main"):
    if (
        isinstance(remaining, bool)
        or not isinstance(remaining, (int, float))
        or not math.isfinite(remaining)
    ):
        return None
    if not 0 <= remaining <= 100:
        return None
    if isinstance(reset, str):
        try:
            reset = dt.datetime.fromisoformat(reset.replace("Z", "+00:00")).timestamp()
        except ValueError:
            reset = None
    if reset is not None and (
        not isinstance(reset, (int, float)) or reset <= time.time()
    ):
        return None
    return {"label": label, "left": round(remaining, 5), "reset": reset, "group": group}


def record(plan, models, windows, **extra):
    return dict(
        signed=True,
        state="connected",
        plan=plan,
        models=list(dict.fromkeys(m for m in models if MODEL_ID.fullmatch(m))),
        windows=[x for x in windows if x],
        **extra,
    )


def account_id(provider, *identity):
    """A stable tag that matches one login across machines. Never the email itself."""
    if not all(identity):
        return None
    text = "\n".join([provider, *map(str, identity)]).casefold()
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def codex_limits(data):
    limits = data.get("rateLimits") or {}
    out = []
    for k in ("primary", "secondary"):
        w = limits.get(k) or {}
        minutes = w.get("windowDurationMins")
        if w.get("usedPercent") is not None:
            label = {300: "5 hours", 10080: "Weekly"}.get(
                minutes, str(minutes) + " min" if minutes else k.title()
            )
            out.append(window(label, 100 - w["usedPercent"], w.get("resetsAt")))
    return out


def codex(cwd):
    with sp.Popen(
        [executable("codex"), "app-server"],
        cwd=cwd,
        env=ENV,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
        text=True,
    ) as child:

        def request(i, method, params=None):
            message = {"method": method}
            if i:
                message["id"] = i
            if params is not None:
                message["params"] = params
            child.stdin.write(json.dumps(message) + "\n")
            child.stdin.flush()
            if not i:
                return
            for line in child.stdout:
                r = json.loads(line)
                if r.get("id") == i and "method" not in r:
                    return r.get("result") or {}
            raise CheckError("App server unavailable")

        try:
            request(
                1,
                "initialize",
                {"clientInfo": {"name": "subway", "version": "1.0"}},
            )
            request(None, "initialized")
            response = request(2, "account/read", {"refreshToken": False})
            if "account" not in response:
                raise CheckError("Account check failed")
            acct = response["account"]
            if acct is None:
                raise CheckError("Sign in with ChatGPT", "login")
            if acct.get("type") != "chatgpt":
                raise CheckError("Use ChatGPT login", "other")
            usage = request(3, "account/rateLimits/read")
            models = request(4, "model/list", {"limit": 100}).get("data", [])
            ids = [
                x["id"]
                for x in sorted(models, key=lambda x: not x.get("isDefault"))
                if not x.get("hidden")
            ]
            plan = str(acct.get("planType") or "account").title()
            return record(
                "ChatGPT " + plan,
                ids,
                codex_limits(usage),
                blocked=usage.get("ordinaryUsageAllowed") is False,
                account=account_id(
                    "codex", acct.get("email"), acct.get("workspaceName") or "personal"
                ),
            )
        finally:
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=2)
            except sp.TimeoutExpired:
                child.kill()


def claude_reset(text):
    match = re.search(r"resets (.*?) \(UTC\)", text, re.IGNORECASE)
    if not match:
        return None
    now = dt.datetime.now(UTC)
    raw = (
        match[1].strip().replace(" at ", " ").replace(" AM", "am").replace(" PM", "pm")
    )
    for fmt in ("%b %d %I:%M%p", "%b %d %I%p", "%I:%M%p", "%I%p"):
        try:
            date = dt.datetime.strptime(raw, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
        if "%b" in fmt:
            date = date.replace(year=now.year)
            if date < now - dt.timedelta(days=180):
                date = date.replace(year=now.year + 1)
        else:
            date = date.replace(year=now.year, month=now.month, day=now.day)
            if date < now:
                date += dt.timedelta(days=1)
        return date.timestamp() if date < now + dt.timedelta(days=8) else None


def claude_limits(report):
    if isinstance(report, list):
        report = report[-1]
    if (
        report.get("is_error") is not False
        or report.get("num_turns") != 0
        or report.get("total_cost_usd") != 0
        or report.get("duration_api_ms") != 0
        or report.get("modelUsage")
        or any(v for k, v in report.get("usage", {}).items() if k.endswith("_tokens"))
    ):
        raise CheckError("Unverified quota response")
    rows = []
    for line in report.get("result", "").splitlines():
        m = re.match(
            r"Current (session|week)(?: \(([^)]+)\))?:\s*([0-9.]+)% used",
            line,
            re.IGNORECASE,
        )
        if not m:
            continue
        period, scope, pct = m.groups()
        group = "main" if not scope or scope.lower() == "all models" else scope.lower()
        label = "5 hours" if period.lower() == "session" else "Weekly"
        rows.append(
            window(
                label if group == "main" else scope + " · " + label,
                100 - float(pct),
                claude_reset(line),
                group,
            )
        )
    return rows


def claude_version(cwd, flags, alias):
    """Which model a name like opus means in this app today. Asking runs no model."""
    try:
        args = [*flags, "--model", alias, "--output-format", "stream-json", "--verbose"]
        for line in run("claude", [*args, "-p", "/model"], cwd).stdout.splitlines():
            event = json.loads(line)
            if event.get("subtype") == "init":
                model = event["model"].split("[")[0]
                return model if MODEL_ID.fullmatch(model) else None
    except (CheckError, ValueError, LookupError, AttributeError, sp.TimeoutExpired):
        pass
    return None


def claude(cwd):
    auth = json.loads(
        run("claude", ["auth", "status", "--json"], cwd, True).stdout or "{}"
    )
    if auth.get("loggedIn") is False:
        raise CheckError("Sign in with Claude", "login")
    if auth.get("loggedIn") is not True or not auth.get("authMethod"):
        raise CheckError("Account check failed")
    if auth["authMethod"] != "claude.ai":
        raise CheckError("Use Claude login", "other")
    # Native local command only. No tools, user hooks, transcript persistence or model turns.
    flags = [
        "--no-session-persistence",
        "--max-turns",
        "0",
        "--restricted",
        "--safe-mode",
        "--setting-sources",
        "",
        "--tools",
        "",
        "--strict-mcp-config",
        "--settings",
        '{"disableAllHooks":true}',
        "--mcp-config",
        '{"mcpServers":{}}',
        "--disallowedTools",
        "mcp__*",
        "--prompt-suggestions",
        "false",
    ]
    usage = [*flags, "--output-format", "json", "-p", "/usage"]
    try:
        rows = claude_limits(json.loads(run("claude", usage, cwd).stdout))
    except (CheckError, ValueError, sp.TimeoutExpired):
        rows = []
    models = ["opus", "sonnet", "fable"]
    with concurrent.futures.ThreadPoolExecutor() as workers:
        found = workers.map(lambda name: claude_version(cwd, flags, name), models)
        versions = {name: model for name, model in zip(models, found) if model}
    return record(
        "Claude " + str(auth.get("subscriptionType") or "account").title(),
        models,
        rows,
        versions=versions,
        account=account_id("claude", auth.get("email"), auth.get("orgId")),
    )


def gemini_limits(data):
    rows = []
    for group in data.get("command", {}).get("data", {}).get("groups", []):
        if "gemini" not in group["name"].lower():
            continue
        for bucket in group["buckets"]:
            if "remaining_fraction" in bucket:
                label = {"5h": "5 hours", "weekly": "Weekly"}.get(
                    bucket["window"], bucket["window"]
                )
                rows.append(
                    window(
                        label,
                        100 * bucket["remaining_fraction"],
                        bucket.get("reset_time"),
                    )
                )
    return rows


def gemini(cwd):
    status = run("gemini", ["login", "--status"], cwd, True)
    if status.returncode == 1:
        raise CheckError("Sign in with Google", "login")
    if status.returncode:
        raise CheckError("Account check failed")
    try:
        rows = gemini_limits(json.loads(run("gemini", ["usage", "--json"], cwd).stdout))
    except (
        CheckError,
        ValueError,
        sp.TimeoutExpired,
        KeyError,
        TypeError,
        AttributeError,
    ):
        rows = []
    models = run("gemini", ["models"], cwd, True)
    email = re.search(r"[\w.+-]+@[\w.-]+\w", status.stdout or "")
    return record(
        "Antigravity",
        [x.split()[0] for x in models.stdout.splitlines() if x.startswith("gemini-")]
        if models.returncode == 0
        else [],
        rows,
        account=account_id("gemini", email and email[0]),
    )


def probe(key):
    state = "retry"
    try:
        with tempfile.TemporaryDirectory(prefix="subway-") as tmp:
            return {"codex": codex, "claude": claude, "gemini": gemini}[key](tmp)
    except CheckError as err:
        message = str(err)
        state = err.state
    except sp.TimeoutExpired:
        message = "Check timed out"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
        message = "Reading unavailable"
    return {
        "signed": False,
        "state": state,
        "plan": message,
        "windows": [],
        "models": [],
    }


def inspect(key):
    # Bound the entire probe, including a stalled app server or interactive login.
    with sp.Popen(
        config.python("pool", key),
        start_new_session=True,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
        text=True,
    ) as worker:
        try:
            text, _ = worker.communicate(timeout=32)
            return json.loads(text)
        except (sp.TimeoutExpired, ValueError):
            try:
                os.killpg(worker.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            return {
                "signed": False,
                "state": "retry",
                "plan": "Check unavailable",
                "windows": [],
                "models": [],
            }


def scan(keys=BINS):
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        readings = dict(zip(keys, pool.map(inspect, keys)))
    return {
        "host": socket.gethostname().split(".")[0],
        "checked": int(time.time()),
        "providers": readings,
    }


def choose_args(key, result, model, require_quota=True):
    if not result.get("signed") or result.get("blocked"):
        raise CheckError("Check sign-in and account status before starting.")
    if model and model not in result["models"]:
        raise CheckError("Model unavailable. Refresh the list.")
    if key == "gemini" and not model:
        raise CheckError("Select an explicit Gemini model.")
    relevant = [w for w in result["windows"] if w["group"] in ("main", model)]
    if require_quota and not any(w["group"] == "main" for w in relevant):
        raise CheckError(
            "Quota unavailable."
        )
    if any(w["left"] <= 0 for w in relevant):
        raise CheckError("Quota exhausted. Choose another account or wait for reset.")
    return ["--model", model] if model else []


def login(key, headless=False):
    args = [executable(key), *LOGIN[key]]
    env = ENV.copy()
    if headless:
        if key == "codex":
            args.append("--device-auth")
        elif key == "gemini":
            args.append("--no-browser")
        else:
            env["BROWSER"] = "true"
    with tempfile.TemporaryDirectory(prefix="subway-login-") as tmp:
        return sp.run(args, env=env, cwd=tmp, check=False).returncode == 0


def offer_install(key):
    _, url = INSTALLERS[key]
    binary = BINS[key]
    if os.geteuid() == 0 or not sys.stdin.isatty():
        print("Run setup in an interactive terminal as the intended non-root user.")
        return False
    if input(
        f"Download and run the {binary} installer from {url}? [y/N] "
    ).lower() not in ("y", "yes"):
        return False
    if install_cli(key):
        return True
    print("Installation failed. See", INSTALL[key])
    return False


def install_cli(key, unattended=False):
    shell, url = INSTALLERS[key]
    if os.geteuid() == 0:
        return False
    # Pass no workspace tokens or provider configuration to an installer.
    env = {
        k: ENV[k] for k in ("HOME", "USER", "PATH", "LANG", "TERM", "SHELL") if k in ENV
    }
    try:
        with tempfile.TemporaryDirectory(prefix="subway-setup-") as directory:

            def execute(args, timeout):
                if not unattended:
                    sp.run(args, cwd=directory, env=env, check=True)
                    return
                # Keep installer output and interactive prompts out of action logs.
                with sp.Popen(
                    args,
                    cwd=directory,
                    env=env,
                    stdin=sp.DEVNULL,
                    stdout=sp.DEVNULL,
                    stderr=sp.DEVNULL,
                    start_new_session=True,
                ) as proc:
                    try:
                        if proc.wait(timeout=timeout):
                            raise CheckError("Installer failed")
                    except sp.TimeoutExpired:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        raise

            execute(
                [
                    "/usr/bin/curl",
                    "-q",
                    "--proto",
                    "=https",
                    "--proto-redir",
                    "=https",
                    "-fsSL",
                    "--max-time",
                    "60",
                    "-o",
                    "install.sh",
                    url,
                ],
                18,
            )
            execute([shell, "install.sh"], 50)
            return True
    except (OSError, sp.SubprocessError, CheckError):
        return False


def connect(headless, keys=BINS, install=False):
    complete = True
    for key in keys:
        binary = BINS[key]
        result = inspect(key)
        if install and result["state"] == "install" and offer_install(key):
            result = inspect(key)
        if result["state"] == "login":
            print(f"{key} · Finish signing in with {binary}", flush=True)
            if not login(key, headless):
                print(f"{key} · Sign-in did not finish")
                complete = False
                continue
            result = inspect(key)
        print(key, "·", result["plan"], flush=True)
        if not result["signed"]:
            complete = False
            if result["state"] == "install":
                print("Install", binary, "from", INSTALL[key])
            elif result["state"] == "other":
                print("This app is signed in another way, so it was left alone.")
        elif not result["windows"]:
            print("Quota unavailable")
        else:
            print(quota_summary(result))
    return complete


def quota_summary(result):
    return (
        " | ".join(f"{w['label']} {w['left']:.2f}% left" for w in result["windows"])
        or "quota unknown"
    )


DEFAULT_MODELS = {
    "codex": "gpt-6.3-astra",
    "claude": "opus",
    "gemini": "gemini-4-neon-high",
}


def starter(snapshot):
    """A first route from the plans already signed in here."""
    stops = [
        {
            "source": "subscription",
            "machine": snapshot["host"],
            "provider": key,
            "model": DEFAULT_MODELS[key]
            if DEFAULT_MODELS[key] in sub["models"]
            else sub["models"][0],
        }
        for key, sub in snapshot["providers"].items()
        if sub["signed"] and sub["models"]
    ]
    return {"version": 1, "name": "Everyday", "color": "blue", "stops": stops}


def hardware():
    """The product family, such as MacBook Pro. Serial numbers never leave this call."""
    if sys.platform != "darwin":
        return "Computer"
    try:
        found = json.loads(
            sp.check_output(
                ["/usr/sbin/system_profiler", "SPHardwareDataType", "-json"], timeout=4
            )
        )["SPHardwareDataType"][0]["machine_name"]
    except (OSError, sp.SubprocessError, ValueError, LookupError, TypeError):
        return "Mac"
    return found if found in MACS else "Mac"


def main():
    """Check one app and print the reading. Used by inspect to bound each check."""
    print(json.dumps(probe(sys.argv[1]), allow_nan=False))
