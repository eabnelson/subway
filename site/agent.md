Set up Subway on this computer for me. It sends each message to the first AI plan, API key or model on a route that can answer, so my agents can share what I already pay for.

Read the docs first: https://get-subway-mycloud.zo.site/docs.txt

1. Check that Python 3.9 or newer is installed. Ask me where to put Subway, then run `git clone https://github.com/eabnelson/subway` there and `cd subway`.
2. Run `python3 -m subway status`. The JSON lists the plans signed in on this computer, with their models and limits, under `machines`.
3. If a plan I want is missing, ask me to run `python3 -m subway connect` in my own terminal. It opens that app's sign-in.
4. Show me what you found and ask which order I want. Write that order as a route in `everyday.json`, using the route format in the docs, and run `python3 -m subway save everyday < everyday.json`.
5. Run `python3 -m subway show everyday`. An empty entry in `reasons` means that stop is ready.
6. Start the dashboard in the background with `python3 -m subway start --no-browser`, and give me the two addresses it prints: the dashboard, and the one my agents can use as a model.

Rules:
- Keep the order I choose.
- Ask before you install anything, and before you add a stop that costs money (an API key or Zo credit).
- Never open, copy or print sign-in files, keys or codes, and never ask me for one in chat.
