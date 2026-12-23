# Contributing

Thanks for helping. Subway has no runtime dependencies, and we would like to keep it that way.

## Run it

```bash
python3 -m subway                        # the dashboard, with your own plans
python3 scripts/build_site.py --serve    # the landing page, demo and docs
```

To try things without touching your own routes, use another folder: `SUBWAY_DATA=/tmp/subway python3 -m subway`.

## Check it

```bash
python3 -m unittest discover -s tests -t .
python3 scripts/check_private.py
```

Tests use stand-ins, so they never call a model or use a plan. They need Python 3.9 or newer. With Node installed, they also check that the front page's example picks the same stops as the router.

## Where things are

| Path | What it holds |
| --- | --- |
| `subway/pool.py` | Reads plans and limits from each provider's app |
| `subway/router.py` | Decides which stop answers, and remembers which are out |
| `subway/web.py` | The dashboard's server and saved routes |
| `subway/dashboard/` | The dashboard. `app.css` and `brand.js` also style the site |
| `subway/model.py`, `apps.py` | Routes as models, so an agent keeps its tools and conversation from stop to stop |
| `subway/zo.py`, `worker.py`, `managed.py` | Zo's API and other machines |
| `site/` | The landing page, sample data and docs |
| `site/ride.js` | The rules behind the front page's example, kept in step with `subway/router.py` |
| `deploy/zo/` | Setup for a managed Zo machine |
| `rune/` | An optional GPU-drawn subscriptions panel. Run `bash rune/build.sh` to add it |

## Before you open a pull request

- Keep the rule that the owner sets the order. Subway never reorders stops.
- If you change what a user sees, update `site/docs.html`, and `site/sample.js` if the demo should show it.
- Never commit real workspace IDs, machine names or settings. `check_private.py` catches the common ones.
