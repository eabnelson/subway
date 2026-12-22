"""Use the same original vector marks in Rune and native form controls."""

import base64
import re
from pathlib import Path

Path("target/marks").mkdir(parents=True, exist_ok=True)
for name, view, body in re.findall(
    r'<symbol id="mark-([^"]+)" viewBox="([^"]+)">(.*?)</symbol>',
    Path("../subway/dashboard/marks.html").read_text(),
    re.S,
):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}">{body}</svg>'
    if name == "gemini":
        svg = base64.b64decode(body.split("base64,")[1].split('"')[0]).decode()
    Path(f"target/marks/{name}.svg").write_text(svg.replace("currentColor", "#111216"))
