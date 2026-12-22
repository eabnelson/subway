"""The managed machine's own subscriptions, run as the user signed in to them.

The service runs as a separate user that cannot read those sign-ins. It may start
this file through sudo and nothing else.
"""

import json
import sys

from subway import pool, router


def main():
    job = json.load(sys.stdin)
    if job["action"] == "scan":
        print(json.dumps(pool.scan()))
    elif job["action"] == "run":
        try:
            print(json.dumps({"text": router.run_cli(job["stop"], job["prompt"])}))
        except router.StopFailed as e:
            print(json.dumps({"error": str(e)}))
