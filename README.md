![Subway: custom routes your agents can share](site/og.jpg)

# Subway

Subway sends each message to the first AI plan, API key or model that can answer. When one hits its limit or goes offline, the next one takes over.

You put your options in order. Each list is a **route**, and each option on it is a **stop**. Subway never changes your order.

![The Subway dashboard with sample data](site/dashboard.png)

## Get it running

You need Python 3.9 or newer, and at least one of [Codex](https://developers.openai.com/codex/cli/), [Claude Code](https://code.claude.com/docs/en/quickstart) or [Antigravity](https://antigravity.google/docs/cli/getting-started/) signed in. There is nothing else to install.

```bash
git clone https://github.com/eabnelson/subway
cd subway
python3 -m subway
```

Subway finds the plans you are signed in to, builds your first route from them and opens the dashboard at `http://127.0.0.1:8070`.

Or have an agent do it: give it [these instructions](site/agent.md).

Any agent on your computer that can use an OpenAI-compatible model can now use your routes. Point it at `http://127.0.0.1:8074/v1` and pick a route's ID as the model. It keeps its own tools and conversation, whichever stop answers.

To send one prompt from the command line:

```bash
echo "Name three uses for a paperclip" | python3 -m subway run everyday
```

## See it first

Try the [demo](https://get-subway-mycloud.zo.site/) with sample data, or read the [docs](https://get-subway-mycloud.zo.site/docs.html). To open both on your computer:

```bash
python3 scripts/build_site.py --serve
```

## What works where

| | On your computer | On a managed [Zo](https://www.zo.computer) machine |
| --- | --- | --- |
| Codex, Claude and Gemini plans | Yes | Yes |
| Routes as models for your agents, with their tools | Any OpenAI-compatible agent | Any Zo Agent |
| API keys and Zo models | With a Zo workspace | Yes |
| Plans on your other computers | No | Yes |

[Set it up on Zo](deploy/zo/README.md).

## Privacy and security

- Subway never opens, copies or moves your sign-in files. It asks each app what is left on your plan.
- The dashboard is only for you: this computer locally, or your own Zo account when hosted.
- Messages go only to stops on the route you use. If a stop fails after getting a message, the next one gets it too.

More in [SECURITY.md](SECURITY.md).

Your plans, keys and Zo credit are billed as usual, and each provider's terms still apply. Check that yours allow the way you use your plan.

## Contribute

[CONTRIBUTING.md](CONTRIBUTING.md) covers running, testing and finding your way around. Agents can use the [Subway skill](skills/subway/SKILL.md) to check and change routes.

Subway is released under the [MIT license](LICENSE). It is an independent project with no ties to any transit agency or to OpenAI, Anthropic or Google. See [NOTICE.md](NOTICE.md) for logos and fonts.
