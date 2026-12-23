# Security

## Report a problem

Use **Report a vulnerability** on the repository's Security tab. Please do not open a public issue. Leave out real keys, sign-in files, workspace IDs and prompts.

## What Subway protects

- **Sign-ins.** Subway asks each provider's own app about its account. It never reads, copies or moves credential files.
- **The dashboard.** Locally it listens on `127.0.0.1` and checks the address and origin of each request. Hosted, it accepts only the Zo user named in its settings.
- **Routes as models.** Locally this listens on `127.0.0.1` and refuses requests from web pages. Hosted, only Zo can reach it, and Zo decides which agents may use it.
- **Prompts.** Each app starts with its own tools, hooks, MCP servers and file access turned off. When an agent uses a route, the app can call only that agent's tools, and the agent runs them. Prompts are never part of a command line, and Subway does not log them.
- **The managed machine.** The web service runs as a user that cannot read the plans' sign-ins. It may start two fixed commands as the user who can.

## What it does not protect

- Anyone who can run programs as you on your computer can use your plans, with or without Subway.
- A message goes to every stop that tries to answer it. Put only providers you trust with it on the route.
- An agent on a route keeps whatever access it already has, and any stop may be the model using it. Give it only what it needs.
- Each plan's app keeps its own copy of an agent's conversation, in the home folder of the user signed in to it. Subway deletes the ones it started after 30 days without use.
