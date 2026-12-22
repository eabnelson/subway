"""Build the landing page, the demo and the docs into dist/.

    python3 scripts/build_site.py            # a folder to publish anywhere
    python3 scripts/build_site.py --serve    # and look at it on this computer

The pages load the dashboard's own stylesheet, logos and code, so they always match it.
docs.txt is the docs page as Markdown, and llms.txt points agents to it. Set SITE_URL if you
publish somewhere other than the project's own site.
"""

import functools
import html
import http.server
import os
from pathlib import Path
import re
import shutil
import sys

from markdown import markdown

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "subway" / "dashboard"
SITE = ROOT / "site"
DIST = ROOT / "dist"
HOME = "https://get-subway-mycloud.zo.site"
URL = os.environ.get("SITE_URL", HOME).rstrip("/")


def used(marks, page):
    """Only the logos a page shows, so its text is not buried under them."""
    names = set(re.findall(r'href="#(mark-[\w-]+)"', page))
    return re.sub(
        r'\s*<symbol[^>]*\bid="([^"]+)".*?</symbol>',
        lambda m: m[0] if m[1] in names else "",
        marks,
        flags=re.S,
    )


def steps(text):
    """The agent instructions as part of the docs page."""
    parts = []
    for block in text.strip().split("\n\n"):
        lines = [re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(x, quote=False)) for x in block.split("\n")]
        if lines[0].startswith("1. "):
            parts.append("<ol>" + "".join("<li>" + x.split(". ", 1)[1] + "</li>\n" for x in lines) + "</ol>")
        elif len(lines) > 1:
            parts.append("<p>" + lines[0] + "</p>\n<ul>" + "".join("<li>" + x[2:] + "</li>\n" for x in lines[1:]) + "</ul>")
    return "\n".join(parts)


def build():
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(APP / "devices", DIST / "devices")
    for source in (
        *(APP / name for name in ("app.css", "app.js", "brand.js", "icon.svg")),
        *(SITE / name for name in ("site.css", "demo.css", "site.js", "example.js", "sample.js", "resin.webp", "grain.svg", "og.png")),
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
    picture = html.escape(URL + "/og.png", quote=True)
    pages["index.html"] = pages["index.html"].replace(
        "</head>",
        f'<meta property="og:image" content="{picture}">\n'
        '<meta name="twitter:card" content="summary_large_image">\n</head>',
    )
    agent = (SITE / "agent.md").read_text().replace(HOME, URL)
    docs = pages["docs.html"].replace("<!-- agent steps -->", steps(agent))
    pages["docs.html"] = docs.replace("<!-- marks -->", used(marks, docs))
    for name, page in pages.items():
        page = page.replace("<!-- marks -->", marks).replace("<!-- agent -->", html.escape(agent))
        (DIST / name).write_text(page)
    title = "# Subway docs\n\nSubway sends each message to the first AI plan, API key or model on a route that can answer.\n\n"
    (DIST / "docs.txt").write_text(title + markdown(docs).replace("](docs.txt)", f"]({URL}/docs.txt)"))
    (DIST / "llms.txt").write_text(
        "# Subway\n\n> Sends each message to the first AI plan, API key or model on a route that can answer.\n\n"
        f"- [Docs]({URL}/docs.txt): everything about Subway in one file, starting with setup\n"
        "- [Source](https://github.com/eabnelson/subway)\n"
    )


if __name__ == "__main__":
    build()
    print("Built", DIST)
    if "--serve" in sys.argv:
        print("Open http://127.0.0.1:8090")
        handler = functools.partial(
            http.server.SimpleHTTPRequestHandler, directory=str(DIST)
        )
        http.server.ThreadingHTTPServer(("127.0.0.1", 8090), handler).serve_forever()
