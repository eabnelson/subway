"""Build the landing page, the demo and the docs into dist/.

    python3 scripts/build_site.py            # a folder to publish anywhere
    python3 scripts/build_site.py --serve    # and look at it on this computer

Set SITE_URL to the published address, such as https://example.com/subway, to give
shared links a preview picture.

The pages load the dashboard's own stylesheet, logos and code, so they always match it.
"""

import functools
import html
import http.server
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "subway" / "dashboard"
SITE = ROOT / "site"
DIST = ROOT / "dist"


def build():
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(APP / "devices", DIST / "devices")
    for source in (
        *(APP / name for name in ("app.css", "app.js", "brand.js", "icon.svg")),
        *(SITE / name for name in ("site.css", "demo.css", "site.js", "ride.js", "sample.js", "og.png")),
    ):
        shutil.copy(source, DIST)
    marks = (APP / "marks.html").read_text()
    demo = (APP / "index.html").read_text()
    head = '<link rel="stylesheet" href="app.css">\n'
    assert head in demo, "the dashboard's head has changed"
    pages = {
        "index.html": (SITE / "index.html").read_text(),
        "docs.html": (SITE / "docs.html").read_text(),
        "demo.html": demo.replace(
            head,
            head
            + '<link rel="stylesheet" href="demo.css">\n'
            + '<script src="sample.js" defer></script>\n',
        ),
    }
    if url := os.environ.get("SITE_URL", "").rstrip("/"):
        picture = html.escape(url + "/og.png", quote=True)
        pages["index.html"] = pages["index.html"].replace(
            "</head>",
            f'<meta property="og:image" content="{picture}">\n'
            '<meta name="twitter:card" content="summary_large_image">\n</head>',
        )
    for name, page in pages.items():
        (DIST / name).write_text(page.replace("<!-- marks -->", marks))


if __name__ == "__main__":
    build()
    print("Built", DIST)
    if "--serve" in sys.argv:
        print("Open http://127.0.0.1:8090")
        handler = functools.partial(
            http.server.SimpleHTTPRequestHandler, directory=str(DIST)
        )
        http.server.ThreadingHTTPServer(("127.0.0.1", 8090), handler).serve_forever()
