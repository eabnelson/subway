import json
import tempfile
import unittest

from subway import config

GOOD = {
    "workspace": "wsp_abc",
    "machines": [{"name": "studio", "id": "res_1", "command": "/bin/subway worker"}],
}


class ConfigTests(unittest.TestCase):
    def load(self, data):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            f.write(json.dumps(data))
            f.flush()
            return config.load(f.name)

    def test_reads_settings_and_machines(self):
        settings, machines = self.load(GOOD)
        self.assertEqual(settings, {"workspace": "wsp_abc"})
        self.assertEqual(machines["studio"]["id"], "res_1")

    def test_mistakes_are_named(self):
        for bad, said in (
            ({"worspace": "wsp_abc"}, "unknown setting"),
            ({"origin": "http://plain.test"}, "origin"),
            ({"machines": [{"name": "a"}]}, "each machine"),
            ({"machines": GOOD["machines"] * 2}, "each machine"),
            ([], "expected"),
        ):
            with self.subTest(bad), self.assertRaisesRegex(config.ConfigError, said):
                self.load(bad)


if __name__ == "__main__":
    unittest.main()
