"""Runs on a connected machine. Two fixed commands, and no arguments from prompts.

`scan` reports which plans are signed in and what is left. `run` fetches the one job
waiting for this machine, checks it and answers it with the plan's own app.
"""

import json
import re
import subprocess as sp
import sys
import time

from subway import config, pool, router


def scan():
    return dict(pool.scan(), host=config.NAME, hardware=pool.hardware())


def fetch():
    request = dict(
        machine_id=config.MACHINE,
        command=f"/usr/bin/cat /var/lib/subway/jobs/{config.NAME}.json",
        timeout_sec=15,
    )
    command = ["zo", "rpc", "zo.machine.exec", "--workspace", config.WORKSPACE]
    if config.ZO_PROFILE:
        command += ["--profile", config.ZO_PROFILE]
    out = sp.run(
        [*command, "--version", "1", "--json", "--input-file", "-"],
        input=json.dumps(request),
        env=pool.ENV,
        text=True,
        capture_output=True,
        timeout=20,
        check=True,
    )
    return json.loads(json.loads(out.stdout)["stdout"])


def accept(job):
    """Take each job once, while it is fresh and only if it is for this machine."""
    stop, now = job["stop"], time.time()
    if not (
        now < job["expires"] <= now + 55
        and re.fullmatch("[a-f0-9]{32}", job["nonce"])
        and stop["source"] == "subscription"
        and stop["machine"] == config.NAME
        and stop["provider"] in pool.BINS
        and isinstance(job["prompt"], str)
        and 0 < len(job["prompt"]) <= router.MAX_PROMPT
    ):
        raise ValueError("Job refused")
    used = config.data() / "consumed"
    used.mkdir(mode=0o700, parents=True, exist_ok=True)
    for old in used.iterdir():
        if old.stat().st_mtime < now - 3600:
            old.unlink(missing_ok=True)
    (used / job["nonce"]).touch(mode=0o600, exist_ok=False)
    return stop, job["prompt"]


def main():
    try:
        if sys.argv[1:] == ["scan"]:
            answer = scan()
        elif sys.argv[1:] == ["run"]:
            try:
                answer = {"text": router.run_cli(*accept(fetch()))}
            except router.StopFailed as e:
                answer = {"error": str(e)}
        else:
            raise ValueError("Unknown command")
        print(json.dumps(answer))
    except Exception:
        # Zo keeps this output, so it never carries details of a failure.
        sys.exit(1)
