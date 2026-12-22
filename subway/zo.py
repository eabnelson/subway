"""Calls the Zo Cloud API as Subway's own service account."""

import fcntl
import http.client
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlencode

from subway import config

CLIENT = Path("/etc/subway/client.json")
TOKEN = None
EXPIRES = 0
LOCK = threading.Lock()


def post(host, path, body, headers, timeout):
    conn = http.client.HTTPSConnection(host, timeout=timeout)
    try:
        conn.request("POST", path, body=body, headers=headers)
        res = conn.getresponse()
        data = json.loads(res.read(8 * 1024 * 1024))
        if res.status != 200:
            raise RuntimeError(
                str(res.status)
                + " "
                + str(
                    data.get("error", {}).get("code")
                    if isinstance(data.get("error"), dict)
                    else "request failed"
                )
            )
        return data
    finally:
        conn.close()


def token():
    global TOKEN, EXPIRES
    with LOCK:
        if not TOKEN or time.time() >= EXPIRES:
            fields = json.loads(CLIENT.read_text())
            fields.update(
                grant_type="client_credentials",
                resource="https://api.zo.computer/zo-system-api",
            )
            auth = post(
                "auth.zo.computer",
                "/zo-system-api/oauth/token",
                urlencode(fields),
                {"Content-Type": "application/x-www-form-urlencoded"},
                12,
            )
            TOKEN = auth["access_token"]
            EXPIRES = time.time() + min(auth.get("expires_in", 300) - 30, 240)
        return TOKEN


def invoke(action, data):
    data = dict(data)
    if action == "machine.exec":
        data.pop("workspace_id", None)
    req = {"input": data, "action": "zo." + action, "options": {"version": 1}}
    return post(
        "api.zo.computer",
        "/zo-system-api/v1/invoke",
        json.dumps(req),
        {
            "Content-Type": "application/json",
            "Zo-Workspace-Id": config.WORKSPACE,
            "Authorization": "Bearer " + token(),
        },
        165 if action in ("machine.exec", "model.generate_text") else 20,
    )["result"]


def ask(name, operation):
    """Run one of the worker's two fixed commands on a connected machine."""
    machine = config.MACHINES[name]
    result = invoke(
        "machine.exec",
        dict(
            machine_id=machine["id"],
            command=machine["command"] + " " + operation,
            timeout_sec=110 if operation == "run" else 45,
        ),
    )
    if result["exit_code"]:
        if operation == "run":
            return {"error": "Not responding"}
        raise RuntimeError("Worker failed")
    return json.loads(result["stdout"])


def dispatch(name, stop, prompt):
    """Hand one job to a connected machine, which reads it with a single cat command."""
    folder = config.data() / "jobs"
    folder.mkdir(mode=0o700, exist_ok=True)
    with (folder / (name + ".lock")).open("a") as lock:
        # Another chat may be using the machine. Wait a moment before moving on.
        for wait in range(30, -1, -1):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if not wait:
                    raise
                time.sleep(1)
        target = folder / (name + ".json")
        draft = folder / (name + ".next")
        job = dict(
            stop=stop,
            prompt=prompt,
            expires=time.time() + 40,
            nonce=os.urandom(16).hex(),
        )
        try:
            draft.write_text(json.dumps(job))
            os.replace(draft, target)
            return ask(name, "run")
        finally:
            draft.unlink(missing_ok=True)
            target.unlink(missing_ok=True)
