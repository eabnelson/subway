# Security

## Report a problem

Use **Report a vulnerability** on the repository's Security tab. Please do not open a public issue. Leave out real keys, sign-in files, workspace IDs and prompts.

## What Subway protects

- **Sign-ins.** Subway asks each provider's own app about its account. It never reads, copies or moves credential files.
- **The dashboard.** Locally it listens on `127.0.0.1` and checks the address and origin of each request. Hosted, it accepts only the Zo user named in its settings.
- **Prompts.** Text runs start each app with its tools, hooks, MCP servers and file access turned off. Prompts are never part of a command line, and Subway does not log them.
- **The managed machine.** The web service runs as a user that cannot read the plans' sign-ins. It may start two fixed commands as the user who can.

## What it does not protect

- Anyone who can run programs as you on your computer can use your plans, with or without Subway.
- A message goes to every stop that tries to answer it. Put only providers you trust with it on the route.
- An Agent on Subway can do whatever its Zo grants allow. Grant it only what it needs.
