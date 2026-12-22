"""The dashboard's web server and the private store behind it."""

from contextlib import contextmanager
from functools import lru_cache
import gzip
import hashlib
import html
import json
import os
from pathlib import Path
import sqlite3

from subway import config, pool, routes

PAGES = Path(__file__).resolve().parent / "dashboard"
LIMIT = 131072
TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ttf": "font/ttf",
    ".wasm": "application/wasm",
}
STATIC = {
    "/" + path.relative_to(PAGES).as_posix(): path
    for path in PAGES.rglob("*")
    if path.suffix in TYPES
}
POLICY = (
    "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
# Set by serve() to the addresses this computer may use, such as 127.0.0.1:8070.
LOCAL = set()


def require(test):
    if not test:
        raise ValueError("invalid input")


@contextmanager
def store():
    folder = config.data()
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    require(
        not folder.is_symlink()
        and folder.stat().st_uid == os.geteuid()
        and not folder.stat().st_mode & 0o077
    )
    db = sqlite3.connect(folder / "subway.db")
    try:
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS routes"
                "(id TEXT PRIMARY KEY, doc TEXT NOT NULL, revision INTEGER NOT NULL)"
            )
            db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def saved(db):
    return [
        {"id": key, "revision": revision, "doc": json.loads(doc)}
        for key, doc, revision in db.execute(
            "SELECT id,doc,revision FROM routes ORDER BY rowid"
        )
    ]


def save(db, key, revision, doc):
    """Store a route. The revision stops one edit from undoing another."""
    require(routes.ROUTE_ID.fullmatch(key) and type(revision) is int and revision >= 0)
    body = json.dumps(routes.check_route(doc), allow_nan=False)
    require(len(body.encode()) <= 65536)
    if revision == 0:
        db.execute("INSERT INTO routes VALUES(?,?,1)", (key, body))
    else:
        changed = db.execute(
            "UPDATE routes SET doc=?, revision=revision+1 WHERE id=? AND revision=?",
            (body, key, revision),
        )
        require(changed.rowcount == 1)


def delete(db, key, revision):
    gone = db.execute("DELETE FROM routes WHERE id=? AND revision=?", (key, revision))
    require(gone.rowcount == 1)


def page():
    """The dashboard, with this installation's name filled in."""
    text = (PAGES / "index.html").read_text()
    marks = (PAGES / "marks.html").read_text()
    rune = " data-rune" if (PAGES / "rune" / "app_bg.wasm").is_file() else ""
    text = text.replace("<!-- marks -->", marks)
    text = text.replace("Your Cloud", html.escape(config.TITLE))
    if config.SKILL:
        rune += f' data-skill="{config.SKILL}"'
    return text.replace('<html lang="en"', '<html lang="en"' + rune).encode()


@lru_cache(maxsize=64)
def packed(path, changed):
    """A file's tag and compressed bytes, worked out once per version of the file."""
    raw = path.read_bytes()
    return '"%s"' % hashlib.sha256(raw).hexdigest()[:20], gzip.compress(raw, 6)


def allowed(env):
    """Only the owner gets in: through Zo's sign-in, or from this computer."""
    if config.HOSTED:
        return bool(
            config.ORIGIN
            and config.OWNER
            and env.get("HTTP_X_FORWARDED_HOST") == config.ORIGIN[8:]
            and env.get("HTTP_X_ZO_VISITOR_USER_ID") == config.OWNER
        )
    # A web page that points its own name at this computer still sends that name.
    return env.get("HTTP_HOST") in LOCAL


def same_origin(env):
    home = config.ORIGIN if config.HOSTED else "http://" + env.get("HTTP_HOST", "")
    return env.get("HTTP_ORIGIN") == home


def read(env):
    size = int(env.get("CONTENT_LENGTH") or 0)
    streamed = not size and env.get("wsgi.input_terminated")
    require(streamed or 0 < size <= LIMIT)
    require(env.get("CONTENT_TYPE", "").split(";")[0] == "application/json")
    raw = env["wsgi.input"].read(LIMIT + 1 if streamed else size)
    require(0 < len(raw) <= LIMIT)
    payload = json.loads(raw)
    require(isinstance(payload, dict))
    return payload


def answer(payload):
    from subway import router

    try:
        return router.request(payload["op"], payload)
    except (router.RouterError, pool.CheckError) as e:
        return {"error": str(e)}
    except (ValueError, LookupError, TypeError, sqlite3.IntegrityError):
        return {"error": "That change is out of date or not valid. Reload and try again."}
    except Exception as e:
        print("request failed:", type(e).__name__, flush=True)
        return {"error": "Subway could not finish that. Try again in a moment."}


def dashboard(env, start):
    def send(status, body, mime="application/json", cache="no-store", extra=()):
        start(
            status,
            [
                ("Content-Type", mime),
                ("Content-Length", str(len(body))),
                ("Cache-Control", cache),
                ("Content-Security-Policy", POLICY),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                ("X-Frame-Options", "DENY"),
                *extra,
            ],
        )
        return [body]

    def refuse(status, text):
        return send(status, json.dumps({"error": text}).encode())

    if not allowed(env):
        return refuse("403 Forbidden", "This Subway belongs to someone else.")
    method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
    if method == "GET" and path == "/":
        return send("200 OK", page(), "text/html; charset=utf-8")
    if method == "GET" and path in STATIC:
        file = STATIC[path]
        tag, small = packed(file, file.stat().st_mtime_ns)
        extra = [("ETag", tag), ("Vary", "Accept-Encoding")]
        # Something between here and the browser may mark the tag as weak.
        if env.get("HTTP_IF_NONE_MATCH", "").replace("W/", "") == tag:
            return send("304 Not Modified", b"", TYPES[file.suffix], "no-cache", extra)
        if "gzip" in env.get("HTTP_ACCEPT_ENCODING", ""):
            extra.append(("Content-Encoding", "gzip"))
            return send("200 OK", small, TYPES[file.suffix], "no-cache", extra)
        return send("200 OK", file.read_bytes(), TYPES[file.suffix], "no-cache", extra)
    if path != "/api/router":
        return refuse("404 Not Found", "There is nothing here.")
    if method != "POST" or not same_origin(env):
        return refuse("403 Forbidden", "Open Subway from its own address.")
    try:
        payload = read(env)
    except (ValueError, RecursionError):
        return refuse("400 Bad Request", "That request was not valid.")
    return send("200 OK", json.dumps(answer(payload)).encode())


def first_route():
    """Someone opening Subway for the first time gets a route that already works."""
    from subway import router

    with store() as db:
        if saved(db):
            return
    doc = pool.starter(router.scan())
    if doc["stops"]:
        with store() as db:
            save(db, "everyday", 0, doc)


def serve(port):
    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

    class Server(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    class Handler(WSGIRequestHandler):
        def log_message(self, *a):
            pass

    LOCAL.update((f"127.0.0.1:{port}", f"localhost:{port}"))
    with make_server("127.0.0.1", port, dashboard, Server, Handler) as server:
        server.serve_forever()
