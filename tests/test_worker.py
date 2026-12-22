import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from subway import config, router, worker, zo

STOP = {"source": "subscription", "machine": "studio", "provider": "codex", "model": "a"}


class WorkerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        machine = dict(name="studio", id="res_1", command="subway worker")
        for change in (
            patch.dict(os.environ, SUBWAY_DATA=folder.name),
            patch.multiple(config, NAME="studio", MACHINES={"studio": machine}),
        ):
            change.start()
            self.addCleanup(change.stop)

    def job(self, **changes):
        return dict(
            dict(stop=STOP, prompt="hi", expires=time.time() + 30, nonce="a" * 32), **changes
        )

    def test_a_job_is_taken_once(self):
        self.assertEqual(worker.accept(self.job()), (STOP, "hi"))
        with self.assertRaises(FileExistsError):
            worker.accept(self.job())

    def test_wrong_or_stale_jobs_are_refused(self):
        for bad in (
            dict(expires=time.time() - 1),
            dict(expires=time.time() + 500),
            dict(nonce="../x"),
            dict(prompt=""),
            dict(stop=dict(STOP, machine="other")),
            dict(stop=dict(STOP, provider="sh")),
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                worker.accept(self.job(**bad))

    def test_the_prompt_stays_out_of_the_command(self):
        seen = {}

        def invoke(action, data):
            seen.update(data, job=json.loads((self.folder / "jobs/studio.json").read_text()))
            return {"exit_code": 0, "stdout": '{"text": "ok"}'}

        with patch.object(zo, "invoke", side_effect=invoke):
            self.assertEqual(zo.dispatch("studio", STOP, "secret plan"), {"text": "ok"})
        self.assertEqual(seen["command"], "subway worker run")
        self.assertEqual(seen["job"]["prompt"], "secret plan")
        self.assertFalse((self.folder / "jobs/studio.json").exists())

    def test_every_connected_machine_is_read_and_an_absent_one_is_offline(self):
        readings = {"studio": {"host": "studio", "checked": 5, "providers": {}}}

        def ask(name, operation):
            return readings[name]

        both = {"studio": {}, "attic": {}}
        with (
            patch.multiple(config, HOSTED=True, MACHINES=both),
            patch.object(zo, "ask", side_effect=ask),
            patch.object(router, "managed", return_value={"checked": 9, "providers": {}}),
        ):
            found = router.scan()["connected"]
        self.assertEqual({k: v["checked"] for k, v in found.items()}, {"studio": 5, "attic": 0})


if __name__ == "__main__":
    unittest.main()
