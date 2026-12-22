"""The format of a route: a name, a line color and an ordered list of stops."""

import re

from subway.pool import BINS, MODEL_ID, CheckError

ROUTE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}")
MACHINE_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,80}")
COLORS = (
    "red",
    "orange",
    "yellow",
    "green",
    "blue",
    "purple",
    "magenta",
    "silver",
    "lime",
    "sky",
    "brown",
    "teal",
)


def check_stop(stop):
    """One stop: a plan on a machine, an API key saved in Zo, or a Zo model."""
    if not isinstance(stop, dict):
        return False
    source, provider, model = (stop.get(k) for k in ("source", "provider", "model"))
    if not isinstance(source, str) or not isinstance(provider, str):
        return False
    if not isinstance(model, str) or not MODEL_ID.fullmatch(model):
        return False
    fields = {"source", "provider", "model"}
    if source == "subscription":
        machine = stop.get("machine")
        return (
            set(stop) == fields | {"machine"}
            and provider in BINS
            and isinstance(machine, str)
            and bool(MACHINE_NAME.fullmatch(machine))
        )
    if set(stop) != fields:
        return False
    if source == "api":
        return bool(re.fullmatch(r"res_[A-Za-z0-9_-]{8,64}", provider))
    return source == "zo" and provider == "Zo"


def check_route(doc):
    if not isinstance(doc, dict) or set(doc) != {"version", "name", "color", "stops"}:
        raise CheckError("A route needs a version, name, color and stops.")
    if type(doc["version"]) is not int or doc["version"] != 1:
        raise CheckError("Only version 1 routes are supported.")
    name = doc["name"]
    if not (
        isinstance(name, str)
        and name.strip()
        and len(name) <= 40
        and name.isprintable()
    ):
        raise CheckError("Give the route a name of up to 40 characters.")
    if doc["color"] not in COLORS:
        raise CheckError("Choose one of these colors: " + ", ".join(COLORS) + ".")
    stops = doc["stops"]
    if not isinstance(stops, list) or not 1 <= len(stops) <= 128:
        raise CheckError("A route needs between 1 and 128 stops.")
    seen = []
    for i, stop in enumerate(stops, 1):
        if not check_stop(stop):
            raise CheckError(f"Stop {i} is not valid.")
        if stop in seen:
            raise CheckError(f"Stop {i} repeats an earlier stop.")
        seen.append(stop)
    return doc
