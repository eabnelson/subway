"""The subway command."""

import argparse
import json
import sys
import threading
import webbrowser

from subway import __version__, config, model, pool, router, web

GUIDE = """\
With no command, Subway opens its dashboard for this computer.

Routes are JSON. To add one, pipe it in:
  subway save quick < quick.json
"""


def parser():
    p = argparse.ArgumentParser(
        prog="subway",
        description="Sends each message to the first AI plan, key or model that can answer.",
        epilog=GUIDE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=__version__)
    commands = p.add_subparsers(dest="command", metavar="command")

    start = commands.add_parser("start", help="open the dashboard on this computer")
    start.add_argument("--port", type=int, default=8070)
    start.add_argument("--models-port", type=int, default=model.PORT)
    start.add_argument("--no-browser", action="store_true")

    connect = commands.add_parser("connect", help="sign in to your plans on this machine")
    connect.add_argument("plans", nargs="*", metavar="plan", help="codex, claude or gemini")
    connect.add_argument("--install", action="store_true", help="offer to install missing apps")
    connect.add_argument("--headless", action="store_true", help="for a machine with no browser")

    commands.add_parser("status", help="print every plan, key, machine and route as JSON")
    show = commands.add_parser("show", help="print one route and what each stop would do")
    run = commands.add_parser("run", help="send the text on standard input to a route")
    save = commands.add_parser("save", help="add or change a route from JSON on standard input")
    for sub in (show, run, save):
        sub.add_argument("route")
    save.add_argument("--revision", type=int, default=0, help="the revision being changed")
    commands.add_parser("request", help="send one dashboard request from standard input")

    # Started by Subway or Zo. See the docs on machines.
    for name in ("worker", "managed", "apps", "acp", "model"):
        commands.add_parser(name).add_argument("args", nargs="*")
    return p


def start(port=8070, browser=True, models_port=model.PORT):
    url = f"http://127.0.0.1:{port}"
    print("Checking the plans signed in on this computer…", flush=True)
    web.first_route()
    print(f"Subway is running at {url}. Press Control-C to stop.", flush=True)
    try:
        models = model.server(models_port)
    except OSError:
        print(f"Port {models_port} is taken, so agents cannot use your routes.", flush=True)
    else:
        threading.Thread(target=models.serve_forever, daemon=True).start()
        print(f"Agents can use your routes as models at http://127.0.0.1:{models_port}/v1.", flush=True)
    if browser:
        threading.Timer(0.4, webbrowser.open, [url]).start()
    try:
        web.serve(port)
    except KeyboardInterrupt:
        print()


def answer(args):
    if args.command == "status":
        return router.state(True)
    if args.command == "request":
        data = json.load(sys.stdin)
        return router.request(data["op"], data)
    if args.command == "save":
        return router.request(
            "save",
            {"id": args.route, "revision": args.revision, "doc": json.load(sys.stdin)},
        )
    state = router.state(True)
    route = next((p for p in state["routes"] if p["id"] == args.route), None)
    if not route:
        raise router.RouterError("There is no route with that ID.")
    if args.command == "show":
        return route
    return router.dispatch(state, args.route, sys.stdin.read(), route["revision"])


def main():
    args = parser().parse_args()
    if args.command in ("worker", "managed", "apps", "acp", "model"):
        from importlib import import_module

        sys.argv = [args.command, *args.args]
        return import_module("subway." + args.command).main()
    if args.command in (None, "start"):
        try:
            if not args.command:
                return start()
            return start(args.port, not args.no_browser, args.models_port)
        except OSError as e:
            sys.exit(f"Could not start: {e.strerror}. Try another port with --port.")
    if args.command == "connect":
        plans = args.plans or list(pool.BINS)
        if not set(plans) <= set(pool.BINS):
            sys.exit("Choose from " + ", ".join(pool.BINS) + ".")
        sys.exit(0 if pool.connect(args.headless, plans, args.install) else 1)
    try:
        print(json.dumps(answer(args), allow_nan=False))
    except (router.RouterError, pool.CheckError) as e:
        sys.exit(json.dumps({"error": str(e)}))
    except (ValueError, LookupError, TypeError):
        sys.exit(json.dumps({"error": "The route, revision or JSON is not valid."}))


if __name__ == "__main__":
    main()
