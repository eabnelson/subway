---
name: subway
description: Check AI plan limits, provider balances and machine status in Subway, and create or change its routes. Use when the user asks about Subway, a route, a stop, or which plan or model will answer.
---

# Subway

Subway sends each message to the first stop on a route that can answer. A **route** is a named, colored, ordered list of **stops**. A stop is a plan on a machine, an API key saved in Zo, or a Zo model.

Any agent that can use an OpenAI-compatible model can use a route as its model: on the user's own computer at `http://127.0.0.1:8074/v1` while Subway runs, with the route's ID as the model. In Zo, pick the route from Subway's model backend.

Run `subway` on the user's own computer, from the repository's `bin` folder if it is not installed. On a managed Zo machine run `subwayctl` instead, with the same arguments.

## Look

- `subway status` prints every plan, key, machine and route as JSON.
- `subway show <route>` prints one route. `reasons` lines up with `stops`, and an empty reason means the stop is ready.

An unknown limit does not rule a stop out, so say it is unknown. Limits belong to the account, so two machines signed in to one account share them.

## Change

- Create: `subway save <id> < route.json`, with a new lowercase ID.
- Edit: `subway save <id> --revision <current revision> < route.json`.
- Change a color, pause a machine or delete a route with `subway request`, sending one of these on standard input:

```json
{"op": "color", "id": "everyday", "revision": 1, "color": "yellow"}
{"op": "pause", "name": "studio", "paused": true}
{"op": "delete", "id": "everyday", "revision": 1}
```

```json
{
  "version": 1,
  "name": "Everyday",
  "color": "blue",
  "stops": [
    {"source": "subscription", "machine": "studio", "provider": "claude", "model": "opus"},
    {"source": "api", "provider": "res_MODEL_BACKEND_ID", "model": "gpt-6.3-astra"},
    {"source": "zo", "provider": "Zo", "model": "anthropic/claude-opus-5-6"}
  ]
}
```

Take machine names, provider IDs and model IDs from `status`. Colors are red, orange, yellow, green, blue, purple, magenta, silver, lime, sky, brown and teal.

## Rules

- The user sets the order. Never reorder stops by cost, provider or time until reset unless asked.
- Before saving, show the order and point out stops that spend money: API keys and Zo credit.
- `subway run <route>` with text on standard input can use any stop on the route, including paid ones. Subway moves between stops by itself, so do not rerun a prompt to switch.
- Pass route names and prompts on standard input. Never build a shell command out of them.
- Never ask for a key, password or sign-in code in chat, print one, or copy sign-in files between machines. For a new sign-in, ask the user to run `subway connect`, or `subway-login` on a managed machine.
