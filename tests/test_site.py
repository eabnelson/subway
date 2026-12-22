import re
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_site  # noqa: E402
from markdown import markdown  # noqa: E402


class SiteTest(unittest.TestCase):
    def test_markdown_keeps_structure(self):
        page = (
            '<nav>skip</nav><article><h2>One</h2><p>Use <code>a &lt; b</code> or\n <a href="#two">two</a>.</p>'
            "<ol><li>First</li><li><strong>Second</strong></li></ol><button>skip</button>"
            "<pre><code>x\n  y</code></pre><table><thead><tr><th>A</th><th>B</th></tr></thead>"
            "<tr><td>1</td><td>2</td></tr></table></article><p>skip</p>"
        )
        self.assertEqual(
            markdown(page),
            "## One\n\nUse `a < b` or two.\n\n1. First\n2. **Second**\n\n```\nx\n  y\n```\n\n"
            "| A | B |\n| --- | --- |\n| 1 | 2 |\n",
        )

    def test_docs_reach_agents_whole(self):
        page = (ROOT / "site" / "docs.html").read_text()
        text = markdown(page.replace("<!-- agent steps -->", build_site.steps((ROOT / "site" / "agent.md").read_text())))
        self.assertEqual(text.count("\n## ") + text.startswith("## "), page.count("<h2>"))
        self.assertIn("python3 -m subway save everyday < everyday.json", text)
        self.assertNotRegex(text, r"</?(p|li|td|span|svg|code)\b")


    def test_every_page_has_a_link_preview(self):
        build_site.build()
        for name in ("index.html", "docs.html"):
            page = (build_site.DIST / name).read_text()
            self.assertNotIn("<!-- preview -->", page)
            found = dict(re.findall(r'<meta (?:property|name)="([^"]+)" content="([^"]*)">', page))
            for tag in ("og:image", "twitter:image"):
                self.assertTrue(found[tag].startswith("https://"))
                # WhatsApp may skip bigger pictures.
                self.assertLess((build_site.DIST / found[tag].rsplit("/", 1)[1]).stat().st_size, 300_000)
            self.assertEqual("og:video" in found, name == "index.html")
        # Messages loads at most 10 MB for one preview.
        self.assertLess((ROOT / "site" / "og.mp4").stat().st_size, 9_000_000)


if __name__ == "__main__":
    unittest.main()
