"""A route used as a model: the agent runs the tools, whichever stop takes each step."""

import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from subway import config, model, router, web

# Stands in for a plan's app. It uses the tools its prompt names, then answers.
APP = """
import json, sys, threading, urllib.request
job = json.loads(sys.stdin.readline())
threading.Thread(target=lambda: (sys.stdin.read(), __import__("os")._exit(0)), daemon=True).start()
def tell(**line): print(json.dumps(line), flush=True)
def mcp(method, **params):
    body = json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)).encode()
    with urllib.request.urlopen(job["tools"], body) as r: return json.loads(r.read())["result"]
with open(%r, "a") as log: log.write(json.dumps(job) + "\\n")
if job["model"] == "spent": tell(error="You've hit your usage limit"); sys.exit()
tell(session=job["session"] or "s-" + job["chat"])
names = [t["name"] for t in mcp("tools/list")["tools"]]
got = []
for word in job["prompt"].split("The user's request:")[-1].split():
    if word.startswith("use:"):
        name = word[4:]
        if "Used " + name in job["prompt"]: continue
        ask = dict(name=name, arguments={"n": 1}) if name in names else dict(
            name="use_new_tool", arguments=dict(name=name, arguments={"n": 1}))
        got.append(mcp("tools/call", **ask)["content"][0]["text"])
        if job["model"] == "dies": tell(error="429 too many requests"); sys.exit()
tell(say="Done", new=True); tell(say=": " + " | ".join(got)); tell(done=True)
"""


def tool(name):
    return dict(type="function", function=dict(name=name, description=name, parameters={"type": "object"}))


def stop(name, provider="claude"):
    return dict(source="subscription", provider=provider, machine="here", model=name)


PAID = dict(source="zo", provider="Zo", model="zo-model")


class ModelTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "jobs"
        self.log.touch()
        script = Path(folder.name) / "app.py"
        script.write_text(APP % str(self.log))
        for p in (
            patch.dict(os.environ, SUBWAY_DATA=folder.name + "/data"),
            patch.object(config, "python", lambda *a: [sys.executable, str(script)]),
            patch.object(router, "scan", self.scan),
            patch.object(router, "sync_cloud", lambda: self.cloud),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.cloud = dict(checked=time.time(), backends=[], models=["zo-model"], balance=5)
        self.server = model.server(0)
        self.station = self.server.RequestHandlerClass.station
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(lambda: [r.close() for r in list(self.station.rides.values())])

    def scan(self):
        plan = dict(signed=True, account="a", windows=[], models=["good", "dies", "spent", "other"])
        providers = dict(claude=plan, codex=dict(plan, account="b"))
        return dict(host="here", checked=time.time(), providers=providers, hardware="Mac")

    def route(self, *stops):
        with web.store() as db:
            web.save(db, "r", 0, dict(version=1, name="R", color="red", stops=list(stops)))

    def post(self, body, headers=()):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        self.addCleanup(c.close)
        c.request("POST", "/v1/chat/completions", json.dumps(body), dict(headers))
        return c.getresponse()

    def step(self, talk, tools=("look",), stream=False):
        res = self.post(dict(model="r", messages=talk, tools=[tool(t) for t in tools], stream=stream))
        raw = res.read()
        self.assertEqual(res.status, 200, raw)
        if not stream:
            return json.loads(raw)["choices"][0]["message"]
        lines = [x[6:] for x in raw.split(b"\n\n") if x.startswith(b"data: ")]
        self.assertEqual(lines.pop(), b"[DONE]")
        said = dict(role="assistant", content="", tool_calls=[])
        for line in lines:
            for choice in json.loads(line)["choices"]:
                said["content"] += choice["delta"].get("content") or ""
                said["tool_calls"] += choice["delta"].get("tool_calls") or []
        return said

    def result(self, said, text="found it"):
        return dict(role="tool", tool_call_id=said["tool_calls"][0]["id"], content=text)

    def jobs(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def test_the_agent_runs_the_tool_and_the_app_carries_on(self):
        self.route(stop("good"))
        talk = [dict(role="system", content="Be kind."), dict(role="user", content="use:look")]
        for stream in (False, True):
            said = self.step(talk, stream=stream)
            call = said["tool_calls"][0]["function"]
            self.assertEqual((call["name"], json.loads(call["arguments"])), ("look", {"n": 1}))
            last = self.step([*talk, said, self.result(said)], stream=stream)
            self.assertEqual(last["content"], "Done: found it")
        self.assertEqual(len(self.jobs()), 2)
        self.assertEqual(self.jobs()[0]["guide"], "Be kind.")

    def test_next_stop_continues_without_repeating(self):
        self.route(stop("dies"), stop("other", "codex"))
        talk = [dict(role="user", content="use:look use:mend")]
        said = self.step(talk, ("look", "mend"))
        talk += [said, self.result(said)]
        said = self.step(talk, ("look", "mend"))
        self.assertEqual(said["tool_calls"][0]["function"]["name"], "mend")
        first, second = self.jobs()
        self.assertEqual((first["app"], second["app"]), ("claude", "codex"))
        self.assertIn("Used look", second["prompt"])
        self.assertIn("found it", second["prompt"])
        # The plan that ran out is passed over by the next message too.
        self.assertIn(router.LIMIT, router.outages().values())

    def test_a_spent_plan_is_passed_over(self):
        self.route(stop("spent"), stop("other", "codex"))
        self.assertEqual(self.step([dict(role="user", content="hi")])["content"], "Done: ")

    def test_a_repeated_request_starts_again_from_the_conversation(self):
        self.route(stop("good"))
        talk = [dict(role="user", content="use:look use:mend")]
        said = self.step(talk, ("look", "mend"))
        talk += [said, self.result(said)]
        one = self.step(talk, ("look", "mend"))
        two = self.step(talk, ("look", "mend"))
        self.assertNotEqual(one["tool_calls"][0]["id"], two["tool_calls"][0]["id"])
        self.assertEqual(len(self.jobs()), 2)
        done = self.step([*talk, two, self.result(two, "mended")], ("look", "mend"))
        self.assertEqual(done["content"], "Done: mended")

    def test_the_next_message_picks_up_the_apps_session(self):
        self.route(stop("good"))
        talk = [dict(role="user", content="hello")]
        talk += [self.step(talk), dict(role="user", content="and again")]
        self.step(talk)
        self.assertTrue(self.jobs()[1]["session"])
        self.assertEqual(self.jobs()[1]["prompt"], "and again")
        # Asked again, that session has moved on, so the whole conversation is sent.
        self.step(talk)
        self.assertFalse(self.jobs()[2]["session"])
        self.assertIn("hello", self.jobs()[2]["prompt"])

    def test_tools_and_messages_that_arrive_midway(self):
        self.route(stop("good"))
        talk = [dict(role="user", content="use:look use:late")]
        said = self.step(talk)
        talk += [said, self.result(said), dict(role="user", content="be quick")]
        said = self.step(talk, ("look", "late"))
        self.assertEqual(said["tool_calls"][0]["function"]["name"], "late")
        done = self.step([*talk, said, self.result(said, "ok")], ("look", "late"))
        self.assertIn("The user added:\nbe quick", done["content"])
        self.assertIn('"name": "late"', done["content"])

    def test_a_plain_model_takes_steps_too(self):
        self.route(PAID)
        answers = [
            dict(output=dict(text="Looking.", calls=[dict(tool="nothing", arguments="{}")])),
            dict(output=dict(text="Looking.", calls=[dict(tool="look", arguments='{"n": 2}')])),
            dict(output=dict(text="All done.", calls=[])),
        ]
        with patch.object(router, "ask_zo", side_effect=answers) as zo, patch("time.sleep"):
            talk = [dict(role="user", content="go")]
            said = self.step(talk)
            self.assertEqual(said["content"], "Looking.")
            self.assertEqual(said["tool_calls"][0]["function"]["name"], "look")
            self.assertEqual(self.step([*talk, said, self.result(said)])["content"], "All done.")
        sent = zo.call_args[0][1]["messages"]
        self.assertEqual([m["role"] for m in sent], ["user", "assistant", "user"])
        self.assertIn("found it", sent[2]["content"][0]["text"])

    def test_a_model_that_cannot_keep_to_a_format(self):
        self.route(dict(source="zo", provider="Zo", model="zo-model"))
        answers = [
            RuntimeError("502 provider_failure"),
            dict(text='Sure: {"text": "", "calls": [{"tool": "look", "arguments": "{}"}]}'),
            dict(text="All done."),
        ]
        self.addCleanup(model.unshaped.clear)
        talk = [dict(role="user", content="hi")]
        with patch.object(router, "ask_zo", side_effect=answers):
            said = self.step(talk)
            self.assertEqual(said["tool_calls"][0]["function"]["name"], "look")
            last = self.step([*talk, said, self.result(said)])
        self.assertEqual(last["content"], "All done.")
        for text, said in (
            ('{"text": "Two."}', "Two."),
            ('It is {"a": 1}.', 'It is {"a": 1}.'),
            ('```json\n{"text": "Two.", "calls": []}\n```', "Two."),
        ):
            self.assertEqual(model.loose(text), dict(text=said, calls=[]))
        self.assertIsNone(model.loose('{"text": "", "calls": [{'))

    def test_long_answers_finish_in_the_background(self):
        calls = [
            RuntimeError("504 execution_deadline_exceeded"),
            {"run_id": "mrun_1"},
            {"status": "running"},
            {"status": "succeeded", "result": {"text": "Done."}},
        ]
        with patch.object(router, "ask_zo", side_effect=calls) as ask, patch("time.sleep"):
            self.assertEqual(model.ask({"model": "m"}), {"text": "Done."})
        self.assertEqual(ask.call_args_list[1].args[1]["mode"], "background")

    def test_old_readings_do_not_hold_up_or_rule_out_a_step(self):
        self.route(stop("good"))
        old = dict(self.scan(), checked=time.time() - 4000)
        spent = json.loads(json.dumps(old))
        spent["providers"]["claude"]["blocked"] = "spent"
        talk = [dict(role="user", content="use:look")]
        for reading, checks in ((old, 0), (spent, 1)):
            router.cache("scan.json", reading)
            router.cache("catalog.json", dict(self.cloud))
            with patch.object(self.station, "checking") as aside:
                aside.acquire.return_value = False
                with patch.object(router, "scan", side_effect=self.scan) as scan:
                    self.assertTrue(self.step(talk)["tool_calls"])
            self.assertEqual(scan.call_count, checks)

    def test_no_stop_is_an_error_not_an_answer(self):
        self.route(stop("spent"))
        res = self.post(dict(model="r", messages=[dict(role="user", content="hi")]))
        self.assertEqual(res.status, 503)
        self.assertIn("at limit", json.loads(res.read())["error"]["message"])

    def test_hanging_up_stops_the_app(self):
        self.route(stop("good"))
        turn = model.Turn(dict(model="r", messages=[dict(role="user", content="use:look")], tools=[tool("look")]))
        self.station.answer(turn)
        self.assertFalse(turn.ride.over)
        turn.leave()
        self.assertTrue(turn.ride.over)
        turn.ride.proc.wait(5)

    def test_only_this_computers_programs_may_ask(self):
        self.route(stop("good"))
        body = dict(model="r", messages=[dict(role="user", content="hi")])
        self.assertEqual(self.post(body, {"Origin": "https://example.com"}).status, 403)
        self.assertEqual(self.post(body, {"Host": "example.com"}).status, 403)

    def test_routes_are_listed_and_chunks_are_read(self):
        self.route(stop("good"))
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        self.addCleanup(c.close)
        c.request("GET", "/v1/models")
        found = json.loads(c.getresponse().read())["data"][0]
        self.assertEqual((found["id"], found["name"], found["context_length"]), ("r", "R", model.WINDOW))
        raw = json.dumps(dict(model="r", messages=[dict(role="user", content="hi")])).encode()
        c.request("POST", "/v1/chat/completions", iter([raw[:9], raw[9:]]), encode_chunked=True,
                  headers={"Transfer-Encoding": "chunked"})
        self.assertEqual(c.getresponse().status, 200)

    def test_other_computers_answer_only_without_tools(self):
        self.route(stop("good"))
        state = router.state()
        turn = model.Turn(dict(model="r", messages=[dict(role="user", content="hi")], tools=[tool("look")]))
        with patch.object(config, "HOSTED", True), patch.object(config, "MACHINES", {"here": {}}):
            with self.assertRaisesRegex(router.StopFailed, router.TEXT_ONLY):
                self.station.attempt(turn, stop("good"), state)


if __name__ == "__main__":
    unittest.main()
