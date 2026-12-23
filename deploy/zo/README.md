# Run Subway on Zo

On your own computer, Subway routes between the plans signed in there. On a managed machine in a [Zo](https://www.zo.computer) workspace it also gets:

- API keys saved in Zo, and the models Zo offers, as stops
- plans signed in on the managed machine, so routes work while your laptop sleeps
- other computers connected to the workspace
- an Agent backend, so a Zo Agent can use a route and keep its tools when a stop drops out

A managed machine and Zo's own models cost Zo credit. Agent backends are not turned on in every workspace yet. The dashboard, keys and machines work without one.

## 1. Create the machine

Create a managed machine from an Ubuntu 24.04 image. One CPU and 2 GB of memory is enough. Give it this command, which restarts Subway if it stops:

```json
["/bin/sh", "-c", "while :; do if [ -x /opt/subway/start ]; then /opt/subway/start; fi; sleep 2; done"]
```

Then, in the machine's terminal:

```bash
git clone https://github.com/eabnelson/subway /root/subway
bash /root/subway/deploy/zo/setup.sh
```

## 2. Give Subway its own identity

Create a service account for Subway and a client credential for it. Save the credential on the machine from a private terminal. Never paste it into a chat.

```bash
umask 077
nano /etc/subway/client.json     # {"client_id": "…", "client_secret": "…"}
chown root:conductor /etc/subway/client.json && chmod 640 /etc/subway/client.json
```

Grant the service account only what your routes use:

| For | Actions |
| --- | --- |
| Zo's models | `zo.model.list`, `zo.model.generate_text`, `zo.model.get_run` |
| Each API key | `zo.model_backend.list`, `zo.model_backend.get_limits` and use of that model backend, plus use of its connection's credential |
| Spend and balance on the dashboard | `zo.billing.get_credit_balance`, `zo.billing.summarize_usage`, `zo.logs.query_aggregate` |

A missing permission shows up as a missing number or an unavailable stop. It does not break the rest.

## 3. Open the dashboard

Create a Website and add a route at `/` with `authenticated` access that points to the machine on port `8070`. Then fill in `/etc/subway/config.json` with your workspace ID, your user ID and the Website's address. [Every field is explained in the docs](../../site/docs.html).

Restart to load it:

```bash
pkill -u conductor gunicorn
```

Only the user in `owner` can open the dashboard. Everyone else gets a 403, even if Zo lets them reach the site.

## 4. Sign in to your plans

In the machine's terminal, run `subway-login`. It offers to install any missing app, then starts that app's own sign-in. Name one to do just that one: `subway-login codex`.

## 5. Add an Agent (optional)

Create an Agent backend on this machine with the agent `custom` and this command, which Zo starts once for each chat:

```json
{"program": "/usr/local/bin/subwayctl", "args": ["acp"]}
```

Then create an Agent on that backend with the working directory `/home/subway` and a route's ID as its model. Do this before you check the backend. A backend that has been checked accepts only the routes a chat has already reported, and a new route appears in the chat's picker after the next chat starts.

The Agent reaches only what you grant it. Do not give it access to the Subway machine or service account, or it could change the thing it runs on.

## 6. Connect another computer (optional)

1. Connect the computer to your workspace and sign in with the `zo` command there.
2. Clone Subway on it and run `python3 -m subway connect`.
3. Save `~/.config/subway/config.json` on it, where `machine` is the ID of the Subway machine:

   ```json
   {"name": "studio", "workspace": "wsp_REPLACE", "machine": "res_REPLACE"}
   ```

4. On the Subway machine, add the computer to `machines` in `/etc/subway/config.json`:

   ```json
   {"name": "studio", "id": "res_REPLACE", "command": "/usr/bin/python3 -I /path/to/subway/bin/subway worker"}
   ```

5. Add two narrow permissions. Match the commands exactly, because prompts never appear in them:
   - The service account may run that command on the computer, followed by ` scan` or ` run`.
   - The computer's signed-in user may run `/usr/bin/cat /var/lib/subway/jobs/studio.json` on the Subway machine. An owner already can.

Restart Subway. The computer appears under Machines, and its plans can be picked as stops. If you move the folder, update the command and the permission together.

## Look after it

- `subwayctl status` prints everything Subway knows as JSON. `subwayctl show everyday` prints one route and why any stop is out.
- To update, pull the repository and run `setup.sh` again.
- Routes are in `/var/lib/subway/subway.db`. Chats are in `record.db` beside it and are deleted after 30 days without use.
