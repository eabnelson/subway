import gzip
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from subway import config, pool, router, web

ROUTE = {
    "version": 1,
    "name": "Everyday",
    "color": "blue",
    "stops": [
        {"source": "subscription", "machine": "laptop", "provider": "claude", "model": "opus"}
    ],
}


class WebTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for change in (
            patch.dict(os.environ, SUBWAY_DATA=folder.name),
            patch.object(web, "LOCAL", {"127.0.0.1:8070"}),
            patch.object(config, "TITLE", "Alex <Cloud>"),
            patch("subway.router.state", side_effect=lambda *a: self.saved()),
        ):
            change.start()
            self.addCleanup(change.stop)

    def saved(self):
        with web.store() as db:
            return {"routes": web.saved(db)}

    def call(self, path, data=None, status=200, **headers):
        raw = json.dumps(data).encode()
        env = {
            "REQUEST_METHOD": "GET" if data is None else "POST",
            "PATH_INFO": path,
            "HTTP_HOST": "127.0.0.1:8070",
            "HTTP_ORIGIN": "http://127.0.0.1:8070",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(raw)),
            "wsgi.input": io.BytesIO(raw),
            **headers,
        }
        sent = []
        body = b"".join(web.dashboard(env, lambda *a: sent.append(a)))
        self.assertEqual(int(sent[0][0][:3]), status, body)
        fields = dict(sent[0][1])
        self.assertIn("frame-ancestors 'none'", fields["Content-Security-Policy"])
        return json.loads(body) if fields["Content-Type"] == "application/json" else body

    def test_page_and_files(self):
        page = self.call("/")
        self.assertIn(b"Alex &lt;Cloud&gt;", page)
        self.assertIn(b'id="mark-claude"', page)
        self.assertIn(b"<svg", self.call("/devices/mini.svg"))
        for path in ("/../router.py", "/devices/../web.py", "/index.html", "/marks.html"):
            self.call(path, status=404)

    def test_files_are_sent_once_and_compressed(self):
        path = web.STATIC["/app.js"]
        tag = web.packed(path, path.stat().st_mtime_ns)[0]
        small = self.call("/app.js", HTTP_ACCEPT_ENCODING="gzip, br")
        self.assertEqual(gzip.decompress(small), path.read_bytes())
        self.assertEqual(self.call("/app.js"), path.read_bytes())
        for known in (tag, "W/" + tag):
            self.assertEqual(self.call("/app.js", status=304, HTTP_IF_NONE_MATCH=known), b"")

    def test_other_sites_cannot_reach_a_local_dashboard(self):
        self.call("/", HTTP_HOST="evil.test:8070", status=403)
        self.call(
            "/api/router",
            {"op": "state"},
            HTTP_HOST="evil.test:8070",
            HTTP_ORIGIN="http://evil.test:8070",
            status=403,
        )
        self.call("/api/router", {"op": "state"}, HTTP_ORIGIN="https://evil.test", status=403)
        self.call("/api/router", {"op": "state"}, CONTENT_TYPE="text/plain", status=400)

    def test_hosted_dashboard_is_for_its_owner(self):
        with patch.multiple(
            config, HOSTED=True, ORIGIN="https://subway.test", OWNER="usr_owner"
        ):
            me = {
                "HTTP_X_FORWARDED_HOST": "subway.test",
                "HTTP_X_ZO_VISITOR_USER_ID": "usr_owner",
                "HTTP_ORIGIN": "https://subway.test",
            }
            self.call("/", **me)
            self.call("/api/router", {"op": "state"}, **me)
            self.call("/", status=403)
            self.call("/", **{**me, "HTTP_X_ZO_VISITOR_USER_ID": "usr_other"}, status=403)
            with patch.object(config, "OWNER", None):
                self.call("/", **{**me, "HTTP_X_ZO_VISITOR_USER_ID": None}, status=403)

    def test_edits_never_undo_each_other(self):
        def post(op, **data):
            return self.call("/api/router", {"op": op, "id": "everyday", **data})

        self.assertEqual(post("save", revision=0, doc=ROUTE)["routes"][0]["revision"], 1)
        self.assertIn("error", post("save", revision=0, doc=ROUTE))
        self.assertEqual(post("save", revision=1, doc=ROUTE)["routes"][0]["revision"], 2)
        self.assertIn("error", post("delete", revision=1))
        self.assertIn("error", post("save", revision=2, doc={**ROUTE, "color": "<svg>"}))
        self.assertIn("error", post("save", revision=2, doc={**ROUTE, "extra": 1}))
        self.assertIn("error", post("save", revision=2, doc={**ROUTE, "stops": []}))
        self.assertIn(
            "repeats", post("save", revision=2, doc={**ROUTE, "stops": ROUTE["stops"] * 2})["error"]
        )
        self.assertEqual(post("delete", revision=2)["routes"], [])

    def test_first_route_uses_what_is_signed_in(self):
        reading = {
            "host": "laptop",
            "providers": {
                "codex": pool.record("Pro", ["gpt-a"], []),
                "claude": pool.record("Max", ["opus", "sonnet"], []),
                "gemini": {"signed": False, "state": "install", "models": []},
            },
        }
        with patch("subway.router.scan", return_value=reading) as scan:
            web.first_route()
            web.first_route()
        scan.assert_called_once()
        stops = self.saved()["routes"][0]["doc"]["stops"]
        self.assertEqual([s["model"] for s in stops], ["gpt-a", "opus"])

    def test_nothing_reaches_zo_without_a_workspace(self):
        with patch.object(config, "WORKSPACE", None), patch("subway.router.sp.run") as run:
            self.assertIsNone(router.ask_zo("model.list"))
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
