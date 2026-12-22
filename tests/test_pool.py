import json
import time
import unittest
from unittest.mock import Mock, patch

from subway import pool


class TestSubscriptions(unittest.TestCase):
    def test_setup_only_selected_provider(self):
        with (
            patch.object(
                pool,
                "inspect",
                side_effect=[
                    {"state": "install"},
                    {"state": "login"},
                    pool.record("Max", [], []),
                ],
            ) as check,
            patch.object(pool, "offer_install", return_value=True) as install,
            patch.object(pool, "login", return_value=True) as login,
            patch("builtins.print"),
        ):
            self.assertTrue(pool.connect(True, ["claude"], install=True))
            self.assertEqual(check.call_count, 3)
            install.assert_called_once_with("claude")
            login.assert_called_once_with("claude", True)

    def test_installer_requires_consent(self):
        with (
            patch.object(pool.os, "geteuid", return_value=501),
            patch.object(pool.sys.stdin, "isatty", return_value=True),
            patch("builtins.input", return_value="n"),
            patch.object(pool.sp, "run") as command,
        ):
            self.assertFalse(pool.offer_install("gemini"))
            command.assert_not_called()

    def test_installer_without_workspace_environment(self):
        with (
            patch.object(pool.os, "geteuid", return_value=501),
            patch.object(pool.sys.stdin, "isatty", return_value=True),
            patch("builtins.input", return_value="y"),
            patch.dict(pool.ENV, {"ZO_CLOUD_ACCESS_TOKEN": "fixture"}),
            patch.object(pool.sp, "run") as command,
        ):
            self.assertTrue(pool.offer_install("codex"))
            self.assertEqual(command.call_count, 2)
            for call in command.call_args_list:
                self.assertNotIn("ZO_CLOUD_ACCESS_TOKEN", call.kwargs["env"])
                self.assertTrue(call.kwargs["check"])
            self.assertIn(
                pool.INSTALLERS["codex"][1], command.call_args_list[0].args[0]
            )

    def test_connect_skips_existing_and_unverified_logins(self):
        signed = pool.record("Existing", [], [])
        for state in ("retry", "install", "other"):
            failed = {"signed": False, "state": state, "plan": "unavailable"}
            with (
                patch.object(pool, "inspect", side_effect=[signed, failed, signed]),
                patch.object(pool, "login") as login,
                patch("builtins.print"),
            ):
                self.assertFalse(pool.connect(True))
                login.assert_not_called()

    def test_login_needs_new_status(self):
        ready = pool.record("Existing", [], [])
        out = {"signed": False, "state": "login", "plan": "Signed out"}
        for after in (ready, out):
            with (
                patch.object(pool, "inspect", side_effect=[out, after, ready, ready]),
                patch.object(pool, "login", return_value=True) as login,
                patch("builtins.print"),
            ):
                self.assertEqual(pool.connect(True), after["signed"])
                login.assert_called_once_with("codex", True)

    def test_headless_login(self):
        for key, expected in [
            ("codex", ["login", "--device-auth"]),
            ("claude", ["auth", "login", "--claudeai"]),
            ("gemini", ["login", "--no-browser"]),
        ]:
            with (
                patch.object(pool, "executable", return_value="/bin/fake"),
                patch.object(
                    pool.sp, "run", return_value=pool.sp.CompletedProcess([], 0)
                ) as proc,
            ):
                self.assertTrue(pool.login(key, True))
                self.assertEqual(proc.call_args.args[0], ["/bin/fake", *expected])
                env = proc.call_args.kwargs["env"]
                self.assertFalse(pool.OMIT.intersection(env))
                if key == "claude":
                    self.assertEqual(env["BROWSER"], "true")

    def test_unavailable_is_not_signed_out(self):
        for stdout, state in [
            ("{}", "retry"),
            ('{"loggedIn":false}', "login"),
            ('{"loggedIn":true,"authMethod":"api_key"}', "other"),
        ]:
            with patch.object(
                pool, "run", return_value=pool.sp.CompletedProcess([], 1, stdout)
            ):
                self.assertEqual(pool.probe("claude")["state"], state)
        with patch.object(pool.shutil, "which", return_value=None):
            self.assertEqual(pool.probe("codex")["state"], "install")

    def test_gemini_quota_offline(self):
        with patch.object(
            pool,
            "run",
            side_effect=[
                pool.sp.CompletedProcess([], 0),
                pool.CheckError("Offline"),
                pool.sp.CompletedProcess([], 0, "gemini-3"),
            ],
        ):
            result = pool.probe("gemini")
            self.assertTrue(result["signed"])
            self.assertEqual(result["windows"], [])
            self.assertEqual(result["models"], ["gemini-3"])

    def test_codex(self):
        self.assertEqual(
            pool.codex_limits(
                {
                    "rateLimits": {
                        "primary": {"windowDurationMins": 10080, "usedPercent": 13}
                    }
                }
            ),
            [pool.window("Weekly", 87)],
        )
        self.assertEqual(pool.codex_limits({}), [])

    def test_gemini(self):
        data = {
            "command": {
                "data": {
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "buckets": [{"window": "5h", "remaining_fraction": 0.7}],
                        },
                        {
                            "name": "Claude and GPT",
                            "buckets": [{"window": "weekly", "remaining_fraction": 0}],
                        },
                    ]
                }
            }
        }
        self.assertEqual(pool.gemini_limits(data), [pool.window("5 hours", 70)])

    def test_claude(self):
        response = {
            "is_error": False,
            "num_turns": 0,
            "duration_api_ms": 0,
            "total_cost_usd": 0,
            "result": "Current session: 20% used\nCurrent week (all models): 0% used\nCurrent week (Fable): 100% used",
        }
        w = pool.claude_limits(response)
        self.assertEqual([x["left"] for x in w], [80, 100, 0])
        r = pool.record("Max", ["fable", "opus"], w)
        self.assertEqual(pool.choose_args("claude", r, "opus"), ["--model", "opus"])
        with self.assertRaises(pool.CheckError):
            pool.choose_args("claude", r, "fable")
        for change in (
            {"num_turns": 1},
            {"total_cost_usd": 1},
            {"is_error": True},
            {"usage": {"input_tokens": 100}},
        ):
            with self.assertRaises(pool.CheckError):
                pool.claude_limits(dict(response, **change))

    def test_claude_versions(self):
        def run(key, args, cwd, optional=False):
            if args[0] == "auth":
                return Mock(stdout='{"loggedIn": true, "authMethod": "claude.ai", "subscriptionType": "max"}')
            if args[-1] == "/usage":
                return Mock(stdout="{}")
            self.assertEqual(args[-2:], ["-p", "/model"])
            name = args[args.index("--model") + 1]
            if name == "sonnet":
                raise pool.CheckError("Check failed")
            events = [{"type": "other"}, {"subtype": "init", "model": f"claude-{name}-9-1[1m]"}]
            return Mock(stdout="\n".join(map(json.dumps, events)))

        with patch.object(pool, "run", side_effect=run):
            found = pool.claude("/tmp")
        self.assertEqual(found["models"], ["opus", "sonnet", "fable"])
        self.assertEqual(
            found["versions"], {"opus": "claude-opus-9-1", "fable": "claude-fable-9-1"}
        )

    def test_missing_or_stale(self):
        r = pool.record(
            "Pro",
            [],
            [pool.window("Weekly", 40, time.time() - 5), pool.window("5h", 102)],
        )
        self.assertEqual(r["windows"], [])
        with self.assertRaises(pool.CheckError):
            pool.choose_args("codex", r, "")
        self.assertEqual(pool.choose_args("codex", r, "", False), [])
        r["blocked"] = True
        with self.assertRaises(pool.CheckError):
            pool.choose_args("codex", r, "", False)

    def test_zero_and_unsigned(self):
        for r in (
            pool.record("Pro", [], [pool.window("Weekly", 0)]),
            {"signed": False},
        ):
            with self.assertRaises(pool.CheckError):
                pool.choose_args("codex", r, "", False)

    def test_no_command_interpolation(self):
        r = pool.record(
            "Pro", ["gpt-6", "--foo", "abc;echo", "a b"], [pool.window("Weekly", 1)]
        )
        self.assertEqual(r["models"], ["gpt-6"])
        with self.assertRaises(pool.CheckError):
            pool.choose_args("codex", r, "--foo")
        self.assertEqual(pool.choose_args("codex", r, "gpt-6"), ["--model", "gpt-6"])


if __name__ == "__main__":
    unittest.main()
