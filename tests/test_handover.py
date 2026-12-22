import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from subway import handover as h

FAKE_APP = """
import json, sys, urllib.request
job = json.loads(sys.stdin.readline())
def ask(method, params):
    body = json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request(job["tools"], body)))
mode = sys.argv[1]
if mode == "gone" and job["session"]:
    print(json.dumps({"text": "", "error": "x", "gone": True}), flush=True)
    sys.exit()
print(json.dumps({"session": job["session"] or "s1"}), flush=True)
if mode != "talk":
    use = {"name": "make", "arguments": {"title": "one"}}
    ask("tools/call", {"name": "use_tool", "arguments": use})
if mode == "die":
    sys.exit(1)
print(json.dumps({"text": job["prompt"] if mode == "talk" else "made it"}), flush=True)
sys.stdin.read()
"""


class FakeZo:
    def __init__(self, broken=()):
        self.calls, self.broken = [], broken

    def tools(self):
        return [{"name": "make", "description": "", "inputSchema": {}}]

    def rules(self):
        return "RULES"

    def ask(self, method, params, timeout=30):
        self.calls.append((params["name"], params["arguments"]))
        if params["name"] in self.broken:
            raise TimeoutError()
        return {"content": [{"type": "text", "text": f"made {len(self.calls)}"}]}


class HandoverTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.record = h.Record(Path(self.folder.name) / "record.db")
        self.addCleanup(self.record.db.close)
        self.door = h.Door(self.record)
        self.addCleanup(self.door.server.server_close)
        self.addCleanup(self.door.server.shutdown)
        self.zo = FakeZo()

    def app(self, mode, name="app"):
        return h.App(name, "m", [sys.executable, "-c", FAKE_APP, mode], quiet=20)

    def loop(self, *steps):
        self.seen = []
        left = list(steps)

        def generate(model, guide, messages, shape):
            self.seen.append(json.dumps(messages))
            return left.pop(0) if left else None

        return h.Loop("key", "m", generate, waits=(0, 0))

    def ride(self, *stops, text="Make one", zo=None):
        trip = h.Trip(self.record, self.door, zo or self.zo, "chat", text)
        lost = []
        for stop in stops:
            try:
                return dict(text=trip.ride(stop), stop=stop.name, lost=lost)
            except h.StopLost as e:
                lost.append(str(e))
        trip.note("This request ended without a reply.")
        raise h.StopLost("No stop is available.")

    REPLY = dict(action="reply", tool="", arguments="", text="finished")
    MAKE = dict(action="tool", tool="make", arguments='{"title":"two"}', text="")

    def test_next_stop_is_told_what_the_lost_one_did(self):
        done = self.ride(self.app("die"), self.loop(self.REPLY))
        self.assertEqual((done["stop"], done["text"]), ("key", "finished"))
        self.assertEqual(len(done["lost"]), 1)
        self.assertEqual(len(self.zo.calls), 1)
        self.assertIn("never repeat a finished step", self.seen[0])
        self.assertIn("made 1", self.seen[0])
        self.assertNotIn(json.dumps(h.LOST)[1:-1], self.seen[0])
        self.assertIn("Make one", self.seen[0])

    def test_lost_result_is_marked_uncertain(self):
        self.ride(self.app("die"), self.loop(self.REPLY), zo=FakeZo(broken=("make",)))
        self.assertIn("may or may not have happened", self.seen[0])
        self.assertIn(json.dumps(h.LOST)[1:-1], self.seen[0])
        self.assertEqual(self.record.events("chat")[1]["state"], h.UNKNOWN)

    def test_refused_request_is_not_uncertain(self):
        class Strict(FakeZo):
            def ask(self, *a):
                raise h.Refused("input is required")

        self.ride(self.loop(self.MAKE, self.REPLY), zo=Strict())
        self.assertIn("nothing happened. input is required", self.seen[1])
        self.assertEqual(self.record.events("chat")[1]["state"], h.FAILED)

    def test_app_only_gets_what_it_missed(self):
        self.ride(self.app("talk"), text="First")
        self.ride(self.loop(self.MAKE, self.REPLY), text="Second")
        reply = self.ride(self.app("talk"), text="Third")["text"]
        self.assertNotIn("First", reply)
        self.assertIn("Second", reply)
        self.assertIn("two", reply)
        self.assertTrue(reply.endswith("Third"))
        self.assertEqual(self.ride(self.app("talk"), text="Fourth")["text"], "Fourth")

    def test_app_that_lost_its_session_starts_from_the_record(self):
        self.ride(self.app("make"), text="First")
        self.assertEqual(self.ride(self.app("gone"), text="Next")["text"], "made it")

    def test_closed_pass_refuses_a_slow_app(self):
        visit = h.Visit(self.record, self.zo, "chat", 1, "app")
        key, url = self.door.open(visit)
        self.door.close(key)
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(urllib.request.Request(url, b"{}"))
        with self.assertRaises(h.StopLost):
            visit.take("use_tool", dict(name="make", arguments={}))
        self.assertEqual(self.zo.calls, [])

    def test_app_stops_at_its_time_limit(self):
        app = h.App("app", "m", [sys.executable, "-c", "import sys; sys.stdin.read()"], 0.3)
        began = time.time()
        with self.assertRaises(h.StopLost):
            self.ride(app)
        self.assertLess(time.time() - began, 5)

    def test_loop_reports_bad_steps_without_sending_them(self):
        wrong = dict(self.MAKE, tool="nope")
        broken = dict(self.MAKE, arguments="{")
        self.ride(self.loop(wrong, broken, self.REPLY))
        self.assertEqual(self.zo.calls, [])
        self.assertIn("does not exist", self.seen[1])
        self.assertIn("Nothing was sent", self.seen[2])

    def test_busy_model_is_asked_again_without_repeating_a_step(self):
        done = self.ride(self.loop(self.MAKE, None, None, self.REPLY))
        self.assertEqual(done["text"], "finished")
        self.assertEqual(len(self.zo.calls), 1)
        with self.assertRaises(h.StopLost):
            self.ride(self.loop(None, None, None))

    def test_long_chats_keep_every_step_of_this_request(self):
        for i in range(50):
            self.record.add("chat", 1, "a", "user", f"old {i} " + "x" * 5_000)
        for i in range(30):
            item = self.record.add("chat", 2, "a", "tool", "{}", f"step{i}", h.SENT)
            self.record.settle(item, h.DONE, "y" * 5_000)
        text = h.catch_up(self.record.events("chat"), 2, budget=20_000)
        self.assertLess(len(text), 21_000)
        self.assertTrue(all(f"step{i} " in text for i in range(30)))
        self.assertIn("old 49", text)
        self.assertIn("older items left out", text)

    def test_shortened_item_can_be_read_in_full(self):
        item = self.record.add("chat", 1, "a", "tool", "{}", "read", h.SENT)
        self.record.settle(item, h.DONE, "z" * 9_000 + "end")
        visit = h.Visit(self.record, self.zo, "chat", 2, "app")
        found = visit.take("read_history", {"item": item})
        self.assertTrue(h.text_of(found).endswith("end"))
        other = h.Visit(self.record, self.zo, "other chat", 1, "app")
        self.assertIn("No such item", h.text_of(other.take("read_history", {"item": item})))


    def test_interrupted_request_is_not_repeated_by_the_next_one(self):
        with self.assertRaises(h.StopLost):
            self.ride(self.app("die"), text="Make one")
        self.ride(self.loop(self.REPLY), text="Did it work?")
        self.assertIn("ended before it got a reply", self.seen[0])
        self.assertIn("made 1", self.seen[0])
        self.assertIn("Make one", self.seen[0])
        self.ride(self.loop(self.REPLY), text="Thanks")
        self.assertNotIn("ended before it got a reply", self.seen[0])

    def test_call_cut_off_by_a_restart_is_uncertain(self):
        self.record.add("chat", 1, "", "user", "Go")
        self.record.add("chat", 1, "app", "tool", "{}", "make", h.SENT)
        self.ride(self.loop(self.REPLY), text="Carry on")
        self.assertIn("may or may not have happened", self.seen[0])
        self.assertIn(json.dumps(h.LOST)[1:-1], self.seen[0])

    def test_session_named_before_the_cut_is_kept(self):
        self.ride(self.app("die"), self.loop(self.REPLY))
        self.assertEqual(self.record.app("chat", "app"), ("s1", 0))

    def test_cancel_stops_an_app_at_once(self):
        app = h.App("app", "m", [sys.executable, "-c", "import sys; sys.stdin.read()"])
        trip = h.Trip(self.record, self.door, self.zo, "chat", "Go")
        threading.Timer(0.3, trip.cancel).start()
        began = time.time()
        with self.assertRaises(h.StopLost):
            trip.ride(app)
        self.assertLess(time.time() - began, 3)

    def test_tools_are_found_by_name_or_words(self):
        tools = [
            dict(name=f"zo--{n}", description=d, inputSchema={"type": "object"})
            for n, d in (
                ("task--create", "Add a task."),
                ("task--comment--create", "Comment on a task."),
                ("machine--exec", "Run a command."),
            )
        ]
        self.assertEqual(h.find(tools, "zo--machine--exec").count("inputSchema"), 1)
        self.assertIn("task--comment--create", h.find(tools, "comment").splitlines()[0])
        self.assertIn("All tools", h.find(tools, "zebra"))
        self.assertIn("zo--task--: create", h.index(tools))

    def test_long_jobs_shorten_old_results_only(self):
        messages = [h.turn("user", "first")]
        for i in range(40):
            messages += [h.turn("assistant", "{}"), h.turn("user", f"{i} " + "x" * 9_000)]
        out = h.fit(messages, 100_000)
        size = sum(len(m["content"][0]["text"]) for m in out)
        self.assertLess(size, 103_000)
        self.assertEqual((out[0], out[-1]), (messages[0], messages[-1]))
        self.assertEqual(len(out), len(messages))

    def test_old_chats_are_forgotten(self):
        self.record.add("old", 1, "", "user", "x")
        cutoff = time.time() + 0.001
        time.sleep(0.01)
        self.record.add("new", 1, "", "user", "y")
        self.record.forget(cutoff)
        self.assertEqual(self.record.events("old"), [])
        self.assertEqual(len(self.record.events("new")), 1)


if __name__ == "__main__":
    unittest.main()
