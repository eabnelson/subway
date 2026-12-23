"""Where this copy of Subway runs and which Zo workspace it uses, if any.

Subway works on one computer with no configuration at all. A JSON file adds a Zo
workspace, and with it API keys, Zo models and more machines. See the docs for
every field.
"""

import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
FILES = (
    os.environ.get("SUBWAY_CONFIG"),
    Path.home() / ".config" / "subway" / "config.json",
    "/etc/subway/config.json",
)
SHAPES = {
    "workspace": r"wsp_[A-Za-z0-9]+",
    "workspaceName": r"[^\n]{1,80}",
    "title": r"[^\n]{1,40}",
    "zoProfile": r"[A-Za-z0-9._-]{1,80}",
    "origin": r"https://[A-Za-z0-9.-]+",
    "owner": r"usr_[A-Za-z0-9]+",
    "machine": r"res_[A-Za-z0-9]+",
    "modelBackend": r"res_[A-Za-z0-9]+",
    "skill": r"kb_[A-Za-z0-9_]+",
    "name": r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}",
}
CONNECTED = {
    "name": SHAPES["name"],
    "id": SHAPES["machine"],
    "command": r"[^\n]{1,300}",
}


class ConfigError(Exception):
    pass


def check(data, shapes, where):
    for key, value in data.items():
        if key not in shapes:
            raise ConfigError(f"{where}: unknown setting {key!r}.")
        if not isinstance(value, str) or not re.fullmatch(shapes[key], value):
            raise ConfigError(f"{where}: {key!r} is not valid.")
    return data


def load(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise ConfigError(f"Could not read {path}: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("machines", []), list):
        raise ConfigError(f"{path}: expected a JSON object.")
    machines = {}
    for row in data.pop("machines", []):
        check(row, CONNECTED, f"{path} machines")
        if set(row) != set(CONNECTED) or row["name"] in machines:
            raise ConfigError(
                f"{path}: each machine needs its own name, an id and a command."
            )
        machines[row["name"]] = row
    return check(data, SHAPES, path), machines


def find():
    path = FILES[0] or next((p for p in FILES[1:] if os.access(p, os.R_OK)), None)
    return load(path) if path else ({}, {})


try:
    SETTINGS, MACHINES = find()
except ConfigError as e:
    sys.exit(str(e))

# The start script on a Zo machine sets this. Everything else runs locally.
HOSTED = os.environ.get("SUBWAY_HOSTED") == "1"
WORKSPACE = SETTINGS.get("workspace")
WORKSPACE_NAME = SETTINGS.get("workspaceName", "your workspace")
TITLE = SETTINGS.get("title", "Your Cloud" if WORKSPACE else "This computer")
ZO_PROFILE = SETTINGS.get("zoProfile")
ORIGIN = SETTINGS.get("origin")
OWNER = SETTINGS.get("owner")
MACHINE = SETTINGS.get("machine")
MODEL_BACKEND = SETTINGS.get("modelBackend")
SKILL = SETTINGS.get("skill")
NAME = SETTINGS.get("name", "subway")


def data():
    """Private storage for routes, readings and chats."""
    return Path(os.environ.get("SUBWAY_DATA") or Path.home() / ".subway")


def python(module, *args):
    """Run one of Subway's modules on its own, without reading the user's site-packages."""
    code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); from subway import {module}; {module}.main()"
    return [sys.executable, "-I", "-c", code, *args]
