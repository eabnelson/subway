"""The front page example must send a message where the real router would."""

import itertools
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from subway import router

RIDE = Path(__file__).resolve().parent.parent / "site" / "ride.js"
NODE = shutil.which("node")
# Loads the page's own file as the browser does, then answers every case from stdin.
SCRIPT = """
const vm=require('vm'),fs=require('fs');
vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
const answers=cases.map(([route,order,down])=>
 vm.runInThisContext('ride')(order.map(i=>vm.runInThisContext('routes')[route].stops[i]),new Set(down)));
console.log(JSON.stringify({routes:vm.runInThisContext('routes'),things:vm.runInThisContext('things'),answers}));
"""


def ask(cases):
    run = subprocess.run(
        [NODE, "-e", SCRIPT, str(RIDE)],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


def real_stop(stop, things):
    """The example's stop as the router stores it."""
    kind = things[stop["needs"][0]]["kind"]
    if kind == "machine":
        machine, plan = stop["needs"]
        return dict(source="subscription", machine=machine, provider=plan, model=stop["model"])
    if kind == "key":
        return dict(source="api", provider=stop["needs"][0], model=stop["model"])
    return dict(source="zo", provider="Zo", model=stop["model"])


def real_state(stops, things, down):
    """What Subway's own checks would report with these things down."""
    models = sorted({stop["model"] for stop in stops})
    named = lambda kind: [name for name, x in things.items() if x["kind"] == kind]
    return dict(
        machines=[
            dict(
                name=name,
                paused=False,
                checked=0 if name in down else time.time(),
                providers={
                    plan: dict(
                        signed=True,
                        account=plan,
                        models=models,
                        windows=[dict(group="main", left=0 if plan in down else 60)],
                    )
                    for plan in named("plan")
                },
            )
            for name in named("machine")
        ],
        cloudOnline=True,
        cloud=dict(
            models=models,
            balance=0 if "zo" in down else 20,
            backends=[
                dict(id=name, name=name, status="ok", models=models, retry=None, limits=[], balance=0 if name in down else 20)
                for name in named("key")
            ],
        ),
        routes=[dict(id="route", revision=1, doc=dict(stops=stops))],
    )


@unittest.skipUnless(NODE, "needs Node to run the page's code")
class RideTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict("os.environ", SUBWAY_DATA=folder.name)
        env.start()
        self.addCleanup(env.stop)

    def routed(self, stops, things, down):
        """Send one message through router.dispatch, and note which stops it asks."""
        asked = []

        def run(r, s, prompt):
            asked.append(stops.index(r))
            why = router.reason(r, s)
            if why:
                raise router.StopFailed(why)
            return "ok"

        try:
            found = router.dispatch(real_state(stops, things, down), "route", "hello", 1, run=run)
        except router.RouterError as e:
            return dict(answer=-1, asked=asked, error=str(e))
        return dict(
            answer=stops.index(found["stop"]),
            asked=asked,
            skipped=[(stops.index(x["stop"]), x["reason"]) for x in found["skipped"]],
        )

    def test_every_order_and_outage_matches_the_router(self):
        page = ask([])
        things, cases = page["things"], []
        for number, route in enumerate(page["routes"]):
            needs = sorted({need for stop in route["stops"] for need in stop["needs"]})
            for order in itertools.permutations(range(len(route["stops"]))):
                for size in range(len(needs) + 1):
                    cases += [(number, order, down) for down in itertools.combinations(needs, size)]
        # Four routes, 24 orders each, and every mix of the five things each route needs.
        self.assertEqual(len(cases), 4 * 24 * 2**5)
        nowhere = 0
        for (number, order, down), page_says in zip(cases, ask(cases)["answers"]):
            route = page["routes"][number]
            stops = [real_stop(route["stops"][i], things) for i in order]
            real = self.routed(stops, things, down)
            skipped = [(x["at"], x["reason"]) for x in page_says["skipped"]]
            with self.subTest(route=route["name"], order=order, down=down):
                self.assertEqual(page_says["answer"], real["answer"])
                if real["answer"] >= 0:
                    self.assertEqual(skipped, real["skipped"])
                    self.assertEqual(real["asked"], [real["answer"]])
                    self.assertEqual(page_says["again"], [])
                else:
                    nowhere += 1
                    said = "; ".join(
                        f"{stops[at]['provider']} {stops[at]['model']}: {why.lower()}" for at, why in skipped
                    )
                    self.assertEqual(real["error"], f"No stop is available. {said}.")
                    self.assertEqual(page_says["again"], real["asked"])
        self.assertGreater(nowhere, 0)

    def test_words_are_the_routers_own(self):
        page = ask([(0, [0, 1, 2, 3], ["macbook", "claude", "openai"]), (1, [3], ["zo"])])
        reasons = {x["reason"] for answer in page["answers"] for x in answer["skipped"]}
        self.assertEqual(reasons, {router.OFFLINE, router.LIMIT, "Out of credit"})


if __name__ == "__main__":
    unittest.main()
