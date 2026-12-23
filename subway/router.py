"""Decides which stop answers each message, and keeps track of the ones that are unavailable."""

import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import tempfile
import threading
import time

from subway import config, pool, web, zo

UTC = dt.timezone.utc


# A whole turn, including the conversation so far.
MAX_PROMPT = 64_000
TURN_SECONDS = 95
OFFLINE = "Offline"
LIMIT = "At limit"
SILENT = "Not responding"
BUSY = "Busy"
ZO_DOWN = "Reconnect Zo"
TEXT_ONLY = "Can't use Zo tools"
# How long to pass over a stop that just failed, unless a fresh check says more.
COOLDOWN = {OFFLINE: 120, LIMIT: 600, SILENT: 120}
LIMIT_WORDS = re.compile(
    r"(usage|session|weekly|rate|spend(ing)?|credit)[ -]limit|quota"
    r"|(hit|reached|exceeded) your [^.\n]{0,40}limit|out of (extra )?(usage|credits)"
    r"|too many requests|\b429\b",
    re.I,
)


# Turns are text only. The Gemini client loads its owner's MCP servers and can
# read files unless each kind of action is denied for the session.
GEMINI_SETTINGS = json.dumps(
    {
        "permissions": {
            "deny": [
                kind + "(*)"
                for kind in (
                    "command",
                    "unsandboxed",
                    "mcp",
                    "read_file",
                    "write_file",
                    "read_url",
                    "execute_url",
                    "download_url",
                )
            ]
        }
    }
)
GEMINI_NOTE = (
    "This is a text conversation. No tools, files or MCP servers are available, "
    "so answer directly and do not list or call any.\n\n"
)


class RouterError(Exception):
    pass


class StopFailed(RouterError):
    """This stop could not answer, so the turn belongs to the next one."""


def refusal(text):
    return StopFailed(LIMIT if LIMIT_WORDS.search(text[-800:]) else SILENT)


def cached(name):
    try:
        return json.loads((config.data() / name).read_text())
    except (ValueError, OSError):
        return {}


def cache(name, obj):
    folder = config.data()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as out:
        json.dump(obj, out, allow_nan=False)
    os.replace(out.name, folder / name)


def ask_zo(action, payload=None):
    """One Zo Cloud API call, or None when there is no workspace or no answer."""
    if not config.WORKSPACE:
        return None
    one = action in ("model_backend.get_limits", "model_backend.check_liveness")
    data = {} if one else {"workspace_id": config.WORKSPACE}
    data.update(payload or {})
    if config.HOSTED:
        try:
            return zo.invoke(action, data)
        except Exception:
            return None
    command = ["zo", "rpc", "zo." + action, "--version", "1", "--json"]
    if config.ZO_PROFILE:
        command += ["--profile", config.ZO_PROFILE]
    try:
        result = sp.run(
            [*command, "--workspace", config.WORKSPACE, "--input-file", "-"],
            input=json.dumps(data),
            text=True,
            capture_output=True,
            env=pool.ENV,
            timeout=180 if action == "model.generate_text" else 24,
        )
        if not result.returncode:
            return json.loads(result.stdout)
    except (ValueError, OSError, sp.TimeoutExpired):
        pass
    return None


def money(o):
    return float(o["amount"]) if o and o.get("currency") == "USD" else None


def catalog(backends, models, credit, billing, logs, limits, checked):
    costs = {}
    for series in (logs or {}).get("series", []):
        group = series.get("group") or {}
        if "zo.model_backend.id" not in group:
            continue
        account = costs.setdefault(group["zo.model_backend.id"], {})
        total = series["total"]
        account[group.get("zo.model_backend.model_id", "unknown")] = dict(
            requests=total.get("requests"),
            cost=total.get("estimated")
            if total.get("covered") == total.get("requests")
            else None,
        )
    items = []
    for b in backends["model_backends"]:
        i = b["id"]
        if not b.get("connection_id"):
            continue
        model_usage = costs.get(i, {})
        requests = sum(t["requests"] for t in model_usage.values()) if logs else None
        price = (
            sum(t["cost"] for t in model_usage.values())
            if logs and all(t["cost"] is not None for t in model_usage.values())
            else None
        )
        limit = limits.get(i) or {}
        key = limit.get("key") or {}
        items.append(
            dict(
                id=i,
                name=b["display_name"],
                status=b["status"],
                requests=requests,
                modelUsage=model_usage,
                key=b["connection_id"],
                balance=key.get("remaining_usd"),
                cost=price,
                limits=limit.get("windows", []),
                retry=limit.get("retry_at"),
                models=[m["id"] for m in b["models"] if "text" in m["capabilities"]],
            )
        )
    zo_models = [m["id"] for m in models["models"] if "text" in m["capabilities"]]
    spend = (
        sum(
            money(x["recorded_cost"]) or 0
            for x in billing["groups"]
            if x["dimensions"]["product"] == "model_inference"
        )
        if billing
        else None
    )
    return dict(
        checked=checked,
        backends=items,
        models=zo_models,
        cost=spend,
        modelUsage={
            x["dimensions"]["model_id"].removeprefix("zo:"): dict(
                cost=money(x["recorded_cost"]), entries=x["entry_count"]
            )
            for x in (billing or {}).get("groups", [])
            if x["dimensions"]["product"] == "model_inference"
            and x["dimensions"].get("model_id")
        },
        balance=money((credit or {}).get("credit", {}).get("remaining")),
    )


def sync_cloud():
    now = dt.datetime.now(UTC).replace(microsecond=0)
    end = now.isoformat()
    start = now.replace(day=1, hour=0, minute=0, second=0).isoformat()
    query = {
        "bucket": 86400,
        "filter": {
            "start_after": start,
            "start_before": end,
            "where": [{"field": "zo.model_backend.inference", "op": "exists"}],
        },
        "measures": [
            {"name": "requests", "op": "count"},
            {
                "name": "estimated",
                "op": "sum",
                "field": "zo.model_backend.estimated_usd",
            },
            {
                "name": "covered",
                "op": "count",
                "where": [{"field": "zo.model_backend.estimated_usd", "op": "exists"}],
            },
        ],
        "group_by": ["zo.model_backend.id", "zo.model_backend.model_id"],
        "groups": {"limit": 30},
    }
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as workers:
        b = workers.submit(ask_zo, "model_backend.list")
        models = workers.submit(ask_zo, "model.list")
        backends = b.result()
        if not backends or not models.result():
            return None
        credit = workers.submit(ask_zo, "billing.get_credit_balance")
        usage = workers.submit(
            ask_zo,
            "billing.summarize_usage",
            {
                "period": {"start": start, "end": end},
                "group_by": ["product", "model_id"],
            },
        )
        logs = workers.submit(ask_zo, "logs.query_aggregate", query)
        limits = {
            x["id"]: workers.submit(
                ask_zo,
                "model_backend.get_limits",
                {
                    "model_backend_id": x["id"],
                    "refresh_key": x["display_name"] == "OpenRouter",
                },
            )
            for x in backends["model_backends"]
        }
    result = catalog(
        backends,
        models.result(),
        credit.result(),
        usage.result(),
        logs.result(),
        {i: f.result() for i, f in limits.items()},
        int(now.timestamp()),
    )
    cache("catalog.json", result)
    return result


# The managed machine's sign-ins belong to another user, which runs these two for Subway.
AS_OWNER = ["/usr/bin/sudo", "-n", "-u", "subway", str(config.ROOT / "bin" / "subway")]
MANAGED = [*AS_OWNER, "managed"]


def managed(obj):
    out = sp.run(
        MANAGED,
        input=json.dumps(obj),
        capture_output=True,
        text=True,
        timeout=200,
        check=True,
    )
    return json.loads(out.stdout)


def keep_signed(new, old):
    """A check that failed says nothing about sign-in, so keep the last reading."""
    for key, sub in new["providers"].items():
        before = old.get("providers", {}).get(key, {})
        if sub.get("state") == "retry" and before.get("signed"):
            new["providers"][key] = before


def scan():
    """Read every machine's plans. An unreachable machine keeps its last reading."""
    before = cached("scan.json")
    if not config.HOSTED:
        snap = dict(pool.scan(), hardware=pool.hardware())
        keep_signed(snap, before)
        cache("scan.json", snap)
        return snap

    def connected(name):
        try:
            found = zo.ask(name, "scan")
            if found["host"] != name:
                raise ValueError()
            return found
        except Exception:
            last = before.get("connected", {}).get(name)
            return dict(last or {"host": name, "providers": {}}, checked=0)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
        remote = {name: workers.submit(connected, name) for name in config.MACHINES}
        local = workers.submit(managed, {"action": "scan"})
    try:
        snap = local.result()
    except Exception:
        snap = {"providers": {}, "checked": 0}
    snap["host"] = config.NAME
    snap["connected"] = {name: f.result() for name, f in remote.items()}
    keep_signed(snap, before)
    for name, found in snap["connected"].items():
        keep_signed(found, before.get("connected", {}).get(name, {}))
    cache("scan.json", snap)
    return snap


def inventory(machines):
    """Workspace sightings are display-only, separate from routing targets."""
    records = cached("workspace-machines.json")
    if not isinstance(records, list):
        return []
    names = {m["name"].casefold() for m in machines}
    result = []
    for row in records:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            continue
        name = row["name"].strip()
        if not name or name.casefold() in names:
            continue
        if row.get("connectivity") not in ("online", "offline") or not isinstance(
            row.get("observed"), int
        ):
            continue
        names.add(name.casefold())
        result.append(
            dict(
                name=name,
                hardware=str(row.get("hardware") or "Computer"),
                chip=str(row.get("chip") or ""),
                observed=row["observed"],
                connectivity=row["connectivity"],
            )
        )
    return result


def state(force=False, stale=0):
    """Everything the dashboard shows and the router decides on. `stale` accepts readings
    up to that many seconds old, for a caller that refreshes them on the side."""
    with web.store() as db:
        answer = {"routes": web.saved(db)}
        db.execute("CREATE TABLE IF NOT EXISTS paused(name TEXT PRIMARY KEY)")
        paused = {row[0] for row in db.execute("SELECT name FROM paused")}
    local, cloud = cached("scan.json"), cached("catalog.json")
    now = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as workers:
        scanning = syncing = None
        if force or now - local.get("checked", 0) > (stale or 120):
            scanning = workers.submit(scan)
        if force or now - cloud.get("checked", 0) > (stale or 180):
            syncing = workers.submit(sync_cloud)
        if scanning:
            local = scanning.result()
        synced = syncing.result() if syncing else cloud
    answer["zo"] = bool(config.WORKSPACE)
    answer["cloud"] = synced or cloud
    answer["cloudOnline"] = bool(synced)
    answer["machines"] = [
        dict(
            name=name,
            kind="Connected",
            hardware=found.get("hardware"),
            checked=found["checked"],
            providers=found["providers"],
        )
        for name, found in local.get("connected", {}).items()
    ] + [
        dict(
            name=local["host"],
            kind="Managed" if config.HOSTED else "Connected",
            hardware=local.get("hardware"),
            checked=local["checked"],
            providers=local["providers"],
        )
    ]
    for m in answer["machines"]:
        m.update(paused=m["name"] in paused)
    share_limits(answer["machines"])
    answer["outages"] = outages()
    answer["inventory"] = inventory(answer["machines"])
    for route in answer["routes"]:
        route["reasons"] = [
            reason(r, answer) or cooling(r, answer) for r in route["doc"]["stops"]
        ]
    return answer


def share_limits(machines):
    """Usage belongs to the account, so every machine signed into it reads the same."""
    latest = {}
    for m in machines:
        for sub in m["providers"].values():
            tag = sub.get("account")
            if sub.get("signed") and tag and sub["windows"]:
                if tag not in latest or m["checked"] > latest[tag][0]:
                    latest[tag] = (m["checked"], sub["windows"], sub.get("blocked"))
    for m in machines:
        for sub in m["providers"].values():
            if sub.get("signed") and sub.get("account") in latest:
                _, sub["windows"], sub["blocked"] = latest[sub["account"]]


def outage_table(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS outages(key TEXT PRIMARY KEY, reason TEXT, until REAL)"
    )


def outages():
    with web.store() as db:
        outage_table(db)
        db.execute("DELETE FROM outages WHERE until<=?", (time.time(),))
        return dict(db.execute("SELECT key,reason FROM outages"))


def outage_key(r, s, why):
    """What went down: a machine, an account's model, or this one stop."""
    if r["source"] == "subscription":
        if why == OFFLINE:
            return "machine:" + r["machine"]
        if why == LIMIT:
            m = next(m for m in s["machines"] if m["name"] == r["machine"])
            tag = m["providers"].get(r["provider"], {}).get("account")
            if tag:
                return f"account:{tag}:{r['model']}"
    return "stop:" + json.dumps(r, sort_keys=True)


def report(r, s, why=None):
    """Remember a failure, or forget earlier ones once the stop answers."""
    with web.store() as db:
        outage_table(db)
        if why:
            db.execute(
                "INSERT OR REPLACE INTO outages VALUES(?,?,?)",
                (outage_key(r, s, why), why, time.time() + COOLDOWN[why]),
            )
        else:
            db.executemany(
                "DELETE FROM outages WHERE key=?",
                [(outage_key(r, s, x),) for x in COOLDOWN],
            )
    s["outages"] = outages()


def cooling(r, s):
    found = s.get("outages") or {}
    if not found:
        return ""
    return next((x for x in COOLDOWN if found.get(outage_key(r, s, x)) == x), "")


def backend(r, cloud):
    matches = [
        b
        for b in cloud.get("backends", [])
        if r["provider"] == b["id"] or r["provider"] == b["name"]
    ]
    return matches[0] if len(matches) == 1 else None


def reason(r, s):
    """Why the latest check rules this stop out. Unreadable usage never does."""
    if r["source"] == "subscription":
        m = next((m for m in s["machines"] if m["name"] == r["machine"]), None)
        if not m:
            return "Unavailable"
        if m["paused"]:
            return "Paused"
        if time.time() - m["checked"] > 300:
            return OFFLINE
        sub = m["providers"].get(r["provider"], {})
        if not sub.get("signed"):
            return "Sign-in needed"
        if sub.get("blocked"):
            return LIMIT
        if r["model"] and r["model"] not in sub["models"]:
            return "Unavailable"
        try:
            pool.choose_args(r["provider"], sub, r["model"], False)
        except pool.CheckError as e:
            return LIMIT if "exhausted" in str(e) else "Unavailable"
        return ""
    c = s["cloud"]
    if not s["cloudOnline"]:
        return ZO_DOWN
    if r["source"] == "zo":
        if r["model"] not in c["models"]:
            return "Unavailable"
        return "Out of credit" if c["balance"] is not None and c["balance"] <= 0 else ""
    b = backend(r, c)
    if not b or b["status"] != "ok" or r["model"] not in b["models"]:
        return "Unavailable"
    if b["balance"] is not None and float(b["balance"]) <= 0:
        return "At limit"

    def future(reset):
        return (
            reset
            and dt.datetime.fromisoformat(reset.replace("Z", "+00:00")).timestamp()
            > time.time()
        )

    if future(b["retry"]) or any(
        w["model_id"] == r["model"]
        and w["remaining"] == 0
        and future(w.get("reset_at"))
        for w in b["limits"]
    ):
        return "At limit"
    return ""


def run_cli(r, prompt):
    key = r["provider"]
    model = r["model"]
    args = ["--model", model] if model else []
    with tempfile.TemporaryDirectory(prefix="subway-turn-") as cwd:
        out = Path(cwd) / "answer.txt"
        cmd = {
            "codex": [
                "exec",
                "--no-subagents",
                *[
                    x
                    for flag in (
                        "apps",
                        "plugins",
                        "hooks",
                        "computer_use",
                        "shell_tool",
                        "unified_exec",
                        "image_generation",
                        "view_image",
                    )
                    for x in ("--disable", flag)
                ],
                "--ignore-user-config",
                "--skip-git-repo-check",
                "--ephemeral",
                "--sandbox",
                "read-only",
                "-o",
                str(out),
                *args,
                "-",
            ],
            "claude": [
                "-p",
                "--restricted",
                "--safe-mode",
                "--no-session-persistence",
                "--setting-sources",
                "",
                "--tools",
                "",
                "--strict-mcp-config",
                "--mcp-config",
                '{"mcpServers":{}}',
                "--settings",
                '{"disableAllHooks":true}',
                *args,
            ],
            "gemini": [
                "--no-server",
                "--mode",
                "plan",
                "--sandbox",
                "--disable-slash-commands",
                "--settings",
                GEMINI_SETTINGS,
                "--print-timeout",
                "95s",
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--print=",
                *args,
            ],
        }[key]
        if key == "gemini":
            prompt = (
                json.dumps(
                    {"event": "user", "message": {"content": GEMINI_NOTE + prompt}}
                )
                + "\n"
            )
        env = {
            k: v
            for k, v in pool.ENV.items()
            if k
            in {"HOME", "PATH", "USER", "LANG", "TMPDIR", "SHELL", "LOGNAME", "TERM"}
        }
        with sp.Popen(
            [pool.executable(key), *cmd],
            env=env,
            cwd=cwd,
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.PIPE,
            text=True,
            start_new_session=True,
        ) as proc:
            try:
                stdout, stderr = proc.communicate(prompt, timeout=TURN_SECONDS)
            except sp.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.communicate()
                raise StopFailed(SILENT)
        if proc.returncode:
            raise refusal(stdout + "\n" + stderr)
        if key == "gemini":
            try:
                last = json.loads(stdout.strip().splitlines()[-1])["result"]
                if last["status"] != "SUCCESS":
                    raise refusal(json.dumps(last))
                answer = last["response"]
            except (ValueError, LookupError, TypeError):
                raise refusal(stderr)
        else:
            answer = stdout
            if key == "codex":
                answer = out.read_text() if out.exists() else ""
        if not answer.strip():
            raise refusal(stderr)
        return answer.strip()


def answered(reply):
    """Unpack a worker's reply. Workers name the failure instead of crashing."""
    if reply.get("error"):
        raise StopFailed(reply["error"] if reply["error"] in COOLDOWN else SILENT)
    return reply["text"]


def attempt(r, s, prompt):
    try:
        if r["source"] == "subscription":
            if config.HOSTED and r["machine"] in config.MACHINES:
                try:
                    reply = zo.dispatch(r["machine"], r, prompt)
                except BlockingIOError:
                    raise StopFailed(BUSY)
                except Exception:
                    raise StopFailed(OFFLINE)
                text = answered(reply)
            elif config.HOSTED:
                text = answered(
                    managed({"action": "run", "stop": r, "prompt": prompt})
                )
            else:
                text = run_cli(r, prompt)
        else:
            model = r["model"]
            if r["source"] == "api":
                model = "backend:" + backend(r, s["cloud"])["id"] + "/" + model
            result = ask_zo(
                "model.generate_text",
                {"model": model, "prompt": prompt, "mode": "direct"},
            )
            text = (result or {}).get("text")
    except StopFailed:
        raise
    except Exception:
        raise StopFailed(SILENT)
    if not isinstance(text, str) or not text.strip():
        raise StopFailed(SILENT)
    return text


def dispatch(s, key, prompt, revision=None, stopped=lambda: False, run=None):
    """Try the route's stops in the owner's order until one answers.

    By default a turn is text only, with no tools to run, so sending the same
    prompt to the next stop repeats no work beyond the unanswered reply. An Agent
    passes its own `run`, which carries finished work from one stop to the next.
    """
    run = run or attempt
    if not isinstance(prompt, str) or not prompt.strip():
        raise RouterError("Enter a prompt.")
    if len(prompt) > MAX_PROMPT:
        raise RouterError(f"Keep the prompt under {MAX_PROMPT:,} characters.")
    p = next((p for p in s["routes"] if p["id"] == key), None)
    if not p or revision not in (None, p["revision"]):
        raise RouterError("Route changed. Refresh before running.")
    skipped, down = [], set()

    def ride(stops):
        for r in stops:
            if stopped():
                raise RouterError("Cancelled.")
            try:
                text = run(r, s, prompt)
            except StopFailed as e:
                if stopped():
                    # The stop did nothing wrong, so it stays in service.
                    raise RouterError("Cancelled.")
                why = str(e)
                skipped.append({"stop": r, "reason": why})
                down.add(outage_key(r, s, why))
                if why in COOLDOWN:
                    report(r, s, why)
                continue
            if cooling(r, s):
                report(r, s)
            return {"text": text, "stop": r, "skipped": skipped}

    def ready():
        # Lazy, so one failure also rules out later stops that share its cause.
        for r in p["doc"]["stops"]:
            why = reason(r, s) or cooling(r, s)
            if why:
                skipped.append({"stop": r, "reason": why})
            else:
                yield r

    def second_chance():
        # Nothing looked ready. An earlier outage may have passed, so ask those
        # stops before giving up, except any that failed during this turn.
        for r in p["doc"]["stops"]:
            if reason(r, s) in ("", OFFLINE, ZO_DOWN) and not down & {
                outage_key(r, s, x) for x in (*COOLDOWN, BUSY)
            }:
                yield r

    answer = ride(ready()) or ride(second_chance())
    if answer:
        return answer
    whys = {json.dumps(x["stop"], sort_keys=True): x["reason"] for x in skipped}
    raise RouterError(
        "No stop is available. "
        + "; ".join(
            f"{r['provider']} {r['model'] or ''}".strip()
            + ": "
            + whys[json.dumps(r, sort_keys=True)].lower()
            for r in p["doc"]["stops"]
        )
        + "."
    )


def request(op, data):
    """The dashboard's and the command line's shared operations."""
    if op == "state":
        return state(data.get("refresh") is True)
    if op == "run":
        return dispatch(state(), data["id"], data["prompt"], data["revision"])
    if op not in ("save", "delete", "pause", "color"):
        raise RouterError("Unknown operation.")
    with web.store() as db:
        if op == "color":
            row = db.execute(
                "SELECT doc FROM routes WHERE id=? AND revision=?",
                (data["id"], data["revision"]),
            ).fetchone()
            if not row:
                raise RouterError("Route changed. Refresh before choosing a color.")
            doc = dict(json.loads(row[0]), color=data["color"])
            web.save(db, data["id"], data["revision"], doc)
            return {"revision": data["revision"] + 1}
        if op == "pause":
            db.execute("CREATE TABLE IF NOT EXISTS paused(name TEXT PRIMARY KEY)")
            db.execute(
                "INSERT OR IGNORE INTO paused VALUES(?)"
                if data["paused"]
                else "DELETE FROM paused WHERE name=?",
                (data["name"],),
            )
        elif op == "delete":
            web.delete(db, data["id"], data["revision"])
        else:
            if any(
                p["id"] != data["id"]
                and p["doc"]["name"].casefold() == data["doc"]["name"].casefold()
                for p in web.saved(db)
            ):
                raise RouterError("That route name is already in use.")
            web.save(db, data["id"], data["revision"], data["doc"])
    if config.MODEL_BACKEND and (op == "delete" or op == "save" and not data["revision"]):
        # Zo keeps its own list of the routes agents can use. Have it read them again, on the
        # side so the edit does not wait.
        where = {"model_backend_id": config.MODEL_BACKEND}
        threading.Thread(target=ask_zo, args=("model_backend.check_liveness", where)).start()
    return state()
