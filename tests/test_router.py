import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from subway import acp, config, handover, pool, router, web
from subway.zo_mcp import ZoTools

POPEN = subprocess.Popen


class FakeZo:
    def tools(self):
        return []


class FakeStop:
    name = "fake"

    def __init__(self, text="", error="", wait=0):
        self.text, self.error, self.wait = text, error, wait
        self.over = threading.Event()

    def run(self, record, door, visit, request):
        self.over.wait(self.wait)
        if self.error or self.over.is_set():
            raise handover.StopLost(self.error or "Cancelled")
        return self.text, lambda last: None

    def cancel(self):
        self.over.set()


class RoutingTests(unittest.TestCase):
    def test_workspace_inventory_is_display_only(self):
        mini = dict(
            name="spare",
            hardware="Mac mini",
            observed=100,
            connectivity="offline",
            private="ignore",
        )
        targets = [{"name": "studio"}]
        with patch(
            "subway.router.cached", return_value=[mini, dict(mini, name="STUDIO"), mini, {}]
        ):
            rows = router.inventory(targets)
        self.assertEqual([r["name"] for r in rows], ["spare"])
        self.assertEqual(rows[0]["connectivity"], "offline")
        self.assertNotIn("private", rows[0])
        self.assertEqual(
            router.reason(dict(self.mac, machine="spare"), {"machines": targets}),
            "Unavailable",
        )

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(
            os.environ,
            SUBWAY_DATA=folder.name,
        )
        env.start()
        self.addCleanup(env.stop)
        settings = patch.multiple(
            config,
            WORKSPACE="wsp_test",
            ORIGIN="https://subway.test",
            OWNER="owner",
            MACHINES={"studio": dict(name="studio", id="res_1", command="worker")},
        )
        settings.start()
        self.addCleanup(settings.stop)
        self.mac = dict(
            source="subscription", machine="studio", provider="codex", model="a"
        )
        self.api = dict(source="api", provider="res_backend001", model="b")
        self.zo = dict(source="zo", provider="Zo", model="org/c")
        self.doc = dict(
            version=1,
            name="General",
            color="green",
            stops=[self.mac, self.api, self.zo],
        )
        self.machine = dict(
            name="studio",
            kind="Connected",
            paused=False,
            checked=time.time(),
            providers={
                "codex": dict(
                    signed=True, models=["a"], windows=[dict(group="main", left=90)]
                )
            },
        )
        self.backend = dict(
            id=self.api["provider"],
            name="Example",
            status="ok",
            models=["b"],
            balance=None,
            retry=None,
            limits=[],
        )
        self.state = dict(
            machines=[self.machine],
            cloudOnline=True,
            cloud=dict(models=["org/c"], balance=20, backends=[self.backend]),
            routes=[dict(id="general", revision=1, doc=self.doc)],
        )

    def run_turn(self, **extra):
        return router.dispatch(self.state, "general", "hello", 1, **extra)

    def test_zo_hears_about_added_and_deleted_routes(self):
        with patch.object(config, "MODEL_BACKEND", "res_1"), patch.object(
            router, "state"
        ), patch.object(router, "ask_zo") as ask:
            router.request("save", dict(id="general", revision=0, doc=self.doc))
            router.request("save", dict(id="general", revision=1, doc=self.doc))
            router.request("delete", dict(id="general", revision=2))
        call = ("model_backend.check_liveness", {"model_backend_id": "res_1"})
        self.assertEqual([c.args for c in ask.call_args_list], [call, call])

    def test_route_color_edit_is_isolated_and_revision_checked(self):
        with web.store() as db:
            web.save(db, "general", 0, self.doc)
        edit = dict(id="general", revision=1, color="yellow")
        self.assertEqual(router.request("color", edit), {"revision": 2})
        with self.assertRaises(router.RouterError):
            router.request("color", dict(edit, color="blue"))
        with self.assertRaises(pool.CheckError):
            router.request("color", dict(edit, revision=2, color="<svg>"))
        with web.store() as db:
            profile = web.saved(db)[0]
            self.assertEqual(profile["doc"], dict(self.doc, color="yellow"))
            self.assertEqual(profile["revision"], 2)
            web.save(db, "general", 2, dict(profile["doc"], name="Renamed"))
            self.assertEqual(
                web.saved(db)[0]["doc"]["color"], "yellow"
            )

    def stops(self, *routes):
        self.doc["stops"] = list(routes)

    @patch("subway.router.ask_zo", return_value={"text": "ok"})
    def test_stops_run_in_the_owners_order(self, invoke):
        self.stops(self.zo, self.api, self.mac)
        self.assertEqual(self.run_turn()["stop"], self.zo)
        self.stops(self.api, self.zo, self.mac)
        self.assertEqual(self.run_turn()["stop"], self.api)
        self.assertEqual(invoke.call_args.args[1]["model"], "backend:res_backend001/b")

    @patch("subway.router.ask_zo", return_value={"text": "ok"})
    def test_limit_or_offline_moves_on(self, invoke):
        self.machine["providers"]["codex"]["windows"][0]["left"] = 0
        self.backend["balance"] = "0"
        answer = self.run_turn()
        self.assertEqual(answer["stop"], self.zo)
        self.assertEqual(
            [x["reason"] for x in answer["skipped"]], ["At limit", "At limit"]
        )
        self.machine["checked"] = 0
        self.assertEqual(router.reason(self.mac, self.state), "Offline")

    def test_failed_check_keeps_the_last_sign_in(self):
        good = {"signed": True, "state": "connected", "models": ["a"]}
        failed = {"signed": False, "state": "retry", "models": []}
        out = {"signed": False, "state": "login", "models": []}
        new = {"providers": {"gemini": failed, "claude": out, "codex": failed}}
        router.keep_signed(new, {"providers": {"gemini": good, "claude": good}})
        self.assertEqual(
            new["providers"], {"gemini": good, "claude": out, "codex": failed}
        )

    def test_unreadable_usage_never_blocks_a_stop(self):
        self.machine["providers"]["codex"]["windows"] = []
        self.state["cloud"]["balance"] = None
        self.assertEqual(router.reason(self.mac, self.state), "")
        self.assertEqual(router.reason(self.zo, self.state), "")

    @patch("subway.config.HOSTED", True)
    @patch("subway.zo.dispatch")
    @patch("subway.router.ask_zo", return_value={"text": "ok"})
    def test_refused_silent_and_dead_stops_fall_through(self, invoke, mac):
        other = dict(self.mac, model="z")
        self.machine["providers"]["codex"]["models"].append("z")
        self.stops(self.mac, other, self.api)
        for failure, calls, why in (
            ({"error": "At limit"}, 2, "At limit"),
            ({"error": "Not responding"}, 2, "Not responding"),
            (TimeoutError(), 1, "Offline"),
        ):
            with self.subTest(why):
                with web.store() as db:
                    router.outage_table(db)
                    db.execute("DELETE FROM outages")
                self.state.pop("outages", None)
                mac.reset_mock()
                mac.side_effect = [failure] * 2
                answer = self.run_turn()
                self.assertEqual(answer["stop"], self.api)
                # A dead machine is asked once, not once per model.
                self.assertEqual(mac.call_count, calls)
                self.assertEqual({x["reason"] for x in answer["skipped"]}, {why})
                # The next message goes straight to the backup.
                self.assertEqual(self.run_turn()["stop"], self.api)
                self.assertEqual(mac.call_count, calls)

    @patch("subway.config.HOSTED", True)
    @patch("subway.zo.dispatch")
    def test_recovery_and_last_resort(self, mac):
        self.stops(self.mac)
        mac.side_effect = TimeoutError
        with self.assertRaisesRegex(router.RouterError, "No stop is available.*offline"):
            self.run_turn()
        mac.assert_called_once()
        # With nothing else left, a cooling stop gets another chance and recovers.
        mac.side_effect = [{"text": "back"}]
        self.assertEqual(self.run_turn()["text"], "back")
        self.assertEqual(router.outages(), {})

    @patch("subway.config.HOSTED", True)
    @patch("subway.zo.dispatch", side_effect=BlockingIOError)
    @patch("subway.router.ask_zo", return_value={"text": "ok"})
    def test_busy_mac_is_not_an_outage(self, invoke, mac):
        self.assertEqual(self.run_turn()["stop"], self.api)
        self.assertEqual(router.outages(), {})

    def test_stopping_a_reply_is_not_an_outage(self):
        over = []

        def run(r, s, prompt):
            over.append(r)
            raise router.StopFailed("Not responding")

        with self.assertRaisesRegex(router.RouterError, "Cancelled"):
            self.run_turn(stopped=lambda: bool(over), run=run)
        self.assertEqual(len(over), 1)
        self.assertEqual(router.outages(), {})

    def test_limits_follow_the_account(self):
        twin = json.loads(json.dumps(self.machine))
        twin.update(name="subway", kind="Managed", checked=time.time() + 5)
        for m in (self.machine, twin):
            m["providers"]["codex"]["account"] = "same"
        twin["providers"]["codex"]["windows"][0]["left"] = 0
        self.state["machines"].append(twin)
        router.share_limits(self.state["machines"])
        self.assertEqual(router.reason(self.mac, self.state), "At limit")
        # A refusal on one machine rules the account out everywhere too.
        for m in (self.machine, twin):
            m["providers"]["codex"]["windows"] = [dict(group="main", left=50)]
        router.report(self.mac, self.state, "At limit")
        there = dict(self.mac, machine="subway")
        self.assertEqual(router.cooling(there, self.state), "At limit")
        twin["providers"]["codex"]["account"] = "another"
        self.assertEqual(router.cooling(there, self.state), "")

    def test_account_ids_hide_the_email(self):
        a = pool.account_id("claude", "Me@Example.com", "org")
        self.assertEqual(a, pool.account_id("claude", "me@example.com", "org"))
        self.assertNotEqual(a, pool.account_id("claude", "me@example.com", "other"))
        self.assertNotIn("example", a)
        self.assertIsNone(pool.account_id("gemini", None))

    def test_clients_run_without_tools(self):
        calls = {}

        def fake(cmd, **kw):
            calls["cmd"] = cmd
            return POPEN(["/bin/sh", "-c", "exit 1"], **kw)

        with (
            patch("subway.pool.executable", return_value="client"),
            patch("subway.router.sp.Popen", side_effect=fake),
        ):
            for key in ("claude", "codex", "gemini"):
                with self.assertRaises(router.StopFailed):
                    router.run_cli(dict(self.mac, provider=key), "hello")
                calls[key] = calls["cmd"]
        cmd = calls["gemini"]
        deny = json.loads(cmd[cmd.index("--settings") + 1])["permissions"]["deny"]
        for kind in ("mcp", "command", "read_file", "write_file", "read_url"):
            self.assertIn(kind + "(*)", deny)
        self.assertNotIn("--dangerously-skip-permissions", cmd)
        cmd = calls["claude"]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        cmd = calls["codex"]
        off = {b for a, b in zip(cmd, cmd[1:]) if a == "--disable"}
        self.assertLessEqual({"shell_tool", "apps", "plugins", "view_image"}, off)
        self.assertIn("--ignore-user-config", cmd)

    def test_client_failures_are_named(self):
        def run(key, script):
            def fake(cmd, **kw):
                return POPEN(["/bin/sh", "-c", script], **kw)

            with (
                patch("subway.pool.executable", return_value="client"),
                patch("subway.router.sp.Popen", side_effect=fake),
            ):
                return router.run_cli(dict(self.mac, provider=key), "hello")

        self.assertEqual(run("claude", "cat"), "hello")
        for script, why in (
            ('echo "You\'ve hit your usage limit" >&2; exit 1', "At limit"),
            ('echo "You\'ve hit your Fable limit"; exit 1', "At limit"),
            ("echo boom >&2; exit 1", "Not responding"),
            ("true", "Not responding"),
        ):
            for key in ("claude", "codex", "gemini"):
                with self.assertRaisesRegex(router.StopFailed, why):
                    run(key, script)
        with patch("subway.router.TURN_SECONDS", 0.2):
            with self.assertRaisesRegex(router.StopFailed, "Not responding"):
                run("claude", "sleep 5")

    @patch("subway.router.state", return_value={})
    def test_saved_routes_reach_the_picker(self, state):
        obj = dict(doc=self.doc, id="general", revision=0)
        router.request("save", obj)
        self.assertEqual(
            acp.options()[0]["options"], [{"value": "general", "name": "General"}]
        )
        obj["revision"] = 1
        obj["doc"]["name"] = "Editing"
        router.request("save", obj)
        with self.assertRaises(ValueError):
            router.request("save", obj)
        self.assertEqual(acp.options()[0]["options"][0]["name"], "Editing")

    @patch.multiple(config, HOSTED=True, ORIGIN="https://subway.test", OWNER="owner")
    @patch("subway.router.state", return_value={"routes": []})
    def test_owner_only_chunked_post(self, state):
        env = dict(
            HTTP_X_FORWARDED_HOST="subway.test",
            HTTP_ORIGIN="https://subway.test",
            REQUEST_METHOD="POST",
            PATH_INFO="/api/router",
            CONTENT_TYPE="application/json",
        )
        env["wsgi.input_terminated"] = True
        env["wsgi.input"] = io.BytesIO(b'{"op":"state"}')
        statuses = []

        def send(code, headers):
            statuses.append(code)

        web.dashboard(env, send)
        env["HTTP_X_ZO_VISITOR_USER_ID"] = "owner"
        response = web.dashboard(env, send)
        self.assertEqual(statuses, ["403 Forbidden", "200 OK"])
        self.assertEqual(json.loads(response[0]), {"routes": []})
        state.assert_called_once()

    def channel(self):
        events = []
        c = acp.Channel(events.append)
        c.events = events
        return c

    def chat(self, session="a"):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        record = handover.Record(Path(folder.name) / "record.db")
        self.addCleanup(record.db.close)
        p = patch("subway.acp.desk", return_value=(record, None))
        p.start()
        self.addCleanup(p.stop)
        self.record = record
        c = self.channel()
        c.session, c.route, c.zo = session, "general", FakeZo()
        return c

    def say(self, c, text):
        c.prompt(1, [{"type": "text", "text": text}])
        return [json.loads(e) for e in c.events]

    def test_chat_carries_on_at_the_next_stop(self):
        stops = {
            "subscription": [FakeStop("Noted."), FakeStop(error="You hit your usage limit")],
            "zo": [FakeStop("from the backup")],
        }
        c = self.chat()
        with (
            patch("subway.router.state", return_value=self.state),
            patch("subway.acp.board", side_effect=lambda r, s: stops[r["source"]].pop(0)),
        ):
            self.stops(self.doc["stops"][0], self.zo)
            self.say(c, "My dog is called Biscuit.")
            events = self.say(c, "What is my dog called?")
        self.assertFalse(any("error" in e for e in events))
        shown = [e["params"]["update"] for e in events if "params" in e]
        self.assertEqual(shown[-1]["content"]["text"], "from the backup")
        self.assertEqual(shown[-2]["sessionUpdate"], "agent_thought_chunk")
        self.assertIn("at limit", shown[-2]["content"]["text"])
        said = [e["body"] for e in self.record.events("a")]
        self.assertEqual(
            said,
            [
                "My dog is called Biscuit.",
                "Noted.",
                "What is my dog called?",
                "from the backup",
            ],
        )
        # Changing the route keeps the conversation too.
        with web.store() as db:
            web.save(db, "other", 0, dict(self.doc, name="Other"))
        c.receive(
            dict(
                id=9,
                method="session/set_config_option",
                params=dict(sessionId="a", configId="model", value="other"),
            )
        )
        self.assertEqual((c.route, c.session), ("other", "a"))

    def test_only_this_machine_runs_apps_with_tools(self):
        mac = dict(source="subscription", machine="studio", provider="codex", model="m")
        here = dict(mac, machine="subway")
        s = dict(
            machines=[dict(name="studio", kind="Connected"), dict(name="subway", kind="Managed")],
            cloud=dict(backends=[dict(id="res_1", name="Key")]),
        )
        with self.assertRaisesRegex(router.StopFailed, "use Zo tools"):
            acp.board(mac, s)
        self.assertEqual(acp.board(here, s).name, "codex")
        api = acp.board(dict(source="api", provider="res_1", model="m"), s)
        self.assertEqual(api.model, "backend:res_1/m")

    def test_long_answers_finish_in_the_background(self):
        calls = [
            RuntimeError("504 execution_deadline_exceeded"),
            {"run_id": "mrun_1"},
            {"status": "running"},
            {"status": "succeeded", "result": {"output": {"action": "reply"}}},
        ]
        with patch("subway.zo.invoke", side_effect=calls) as invoke, patch("time.sleep"):
            self.assertEqual(acp.generate("m", "g", [], {}), {"action": "reply"})
        self.assertEqual(invoke.call_args_list[1].args[1]["mode"], "background")

    def test_model_that_misses_the_format_writes_it_by_hand(self):
        said = 'Sure.\n{"action": "tool", "tool": "make", "arguments": {"a": 1}}'
        calls = [RuntimeError("502 provider_failure"), {"text": said}, {"text": "Hi"}]
        with patch("subway.zo.invoke", side_effect=calls), patch.object(
            acp, "unshaped", set()
        ):
            step = acp.generate("m", "g", [], {})
            self.assertEqual((step["tool"], step["arguments"]), ("make", '{"a": 1}'))
            self.assertIsNone(acp.generate("m", "g", [], {}))

    def test_chat_resumes_after_a_restart(self):
        with web.store() as db:
            web.save(db, "general", 0, self.doc)
        c = self.chat("kept")
        c.save()
        fresh = self.channel()
        fresh.receive(
            dict(id=2, method="session/resume", params=dict(sessionId="kept"))
        )
        self.assertIn("result", json.loads(fresh.events[-1]))
        self.assertEqual(fresh.route, "general")
        lost = self.channel()
        lost.receive(dict(id=2, method="session/resume", params=dict(sessionId="no")))
        self.assertEqual(json.loads(lost.events[-1])["error"]["code"], -32002)

    def test_failed_turn_keeps_the_question(self):
        self.stops(self.zo)
        c = self.chat()
        with (
            patch("subway.router.state", return_value=self.state),
            patch("subway.acp.board", side_effect=lambda r, s: FakeStop(error="gone")),
        ):
            events = self.say(c, "Still there?")
        self.assertIn("No stop is available", events[-1]["error"]["message"])
        kinds = [(e["kind"], e["body"]) for e in self.record.events("a")]
        self.assertEqual(kinds[0], ("user", "Still there?"))
        self.assertEqual(kinds[1][0], "note")

    def test_cancel_stops_the_app_and_says_so(self):
        self.stops(self.zo)
        c = self.chat()
        stop = FakeStop("too late", wait=5)
        began = time.time()
        with (
            patch("subway.router.state", return_value=self.state),
            patch("subway.acp.board", side_effect=lambda r, s: stop),
        ):
            threading.Timer(0.2, c.receive, [dict(method="session/cancel")]).start()
            events = self.say(c, "Go")
        self.assertLess(time.time() - began, 3)
        self.assertEqual(events[-1]["result"], {"stopReason": "cancelled"})
        self.assertIn("stopped", self.record.events("a")[-1]["body"])

    def test_one_process_speaks_for_one_chat(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = dict(os.environ, SUBWAY_DATA=folder.name + "/data")
        with patch.dict(os.environ, env), web.store() as db:
            web.save(db, "general", 0, self.doc)
            web.save(db, "other", 0, dict(self.doc, name="Other"))

        def talk(*messages):
            out = subprocess.run(
                [sys.executable, "-I", str(config.ROOT / "bin" / "subway"), "acp"],
                input="".join(m if isinstance(m, str) else json.dumps(m) + "\n" for m in messages),
                capture_output=True,
                text=True,
                timeout=90,
                env=env,
            )
            self.assertEqual((out.returncode, out.stderr), (0, ""))
            return [json.loads(line) for line in out.stdout.splitlines()]

        hello = dict(jsonrpc="2.0", id="zo-init-1", method="initialize", params={})
        first, new, bad = talk(
            hello,
            "not json\n",
            dict(jsonrpc="2.0", id=2, method="session/new", params=dict(mcpServers=[])),
            dict(jsonrpc="2.0", id=3, method="session/set_config_option", params=None),
        )
        self.assertEqual(first["id"], "zo-init-1")
        self.assertEqual(first["result"]["agentCapabilities"]["sessionCapabilities"], {"resume": {}})
        self.assertEqual(len(new["result"]["configOptions"][0]["options"]), 2)
        self.assertEqual(bad["error"]["code"], -32002)
        # The next process picks the same chat up.
        key = new["result"]["sessionId"]
        _, back, chosen = talk(
            hello,
            dict(jsonrpc="2.0", id=2, method="session/resume", params=dict(sessionId=key)),
            dict(
                jsonrpc="2.0",
                id=3,
                method="session/set_config_option",
                params=dict(sessionId=key, configId="model", value="other"),
            ),
        )
        self.assertEqual(back["result"]["configOptions"][0]["currentValue"], "general")
        self.assertEqual(chosen["result"]["configOptions"][0]["currentValue"], "other")
        self.assertIn("JSONDecodeError", (Path(folder.name) / "data" / "agent.log").read_text())

    def test_mcp_credentials_stay_at_zo(self):
        with self.assertRaises(ValueError):
            ZoTools(
                dict(
                    name="zo",
                    type="http",
                    url="https://elsewhere.invalid/zo-system-api/v1/mcp",
                )
            )
        c = self.channel()
        c.receive(dict(method="initialize", id=1))
        c.receive(dict(method="initialize", id=1))
        self.assertEqual(len(c.events), 1)
