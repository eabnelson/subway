"""Fail if a tracked or new file holds a real Zo ID, a home folder or an email address."""

from pathlib import Path
import re
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parent.parent
RULES = {
    "a Zo ID": r"\b(?:wsp|res|usr|kb_fil|chn|cch)_(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{14,}\b",
    "a home folder": r"/(?:Users|home)/(?!subway\b|conductor\b)[a-z][\w.-]+",
    "an email address": r"[\w.+-]+@(?![Ee]xample\.)[\w-]+\.(?:com|io|dev|net|org|computer)\b",
}

files = sp.run(
    ["git", "ls-files", "-co", "--exclude-standard"],
    cwd=ROOT,
    capture_output=True,
    text=True,
    check=True,
).stdout.splitlines()
found = 0
for name in files:
    path = ROOT / name
    if path.suffix == ".lock" or not path.is_file():
        continue
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        continue  # a picture or a video
    for number, line in enumerate(text.splitlines(), 1):
        for what, pattern in RULES.items():
            if match := re.search(pattern, line):
                found += 1
                print(f"{name}:{number}: {what}: {match[0]}")
sys.exit(1 if found else 0)
