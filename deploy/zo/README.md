# Run Subway on Zo

On your own computer, Subway routes between the plans signed in there. On a managed machine in a [Zo](https://www.zo.computer) workspace it also gets:

- API keys saved in Zo, and the models Zo offers, as stops
- plans signed in on the managed machine, so routes work while your laptop sleeps
- other computers connected to the workspace
- routes as models, so any Zo Agent can use one and keep its tools and conversation when a stop drops out

A managed machine and Zo's own models cost Zo credit.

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
| Keeping Zo's list of routes current | `zo.model_backend.check_liveness` on the model backend from step 5, and `zo.machine.publish_port` on the Subway machine, for port `8074` |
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

## 5. Use routes in your Agents (optional)

Subway serves your routes as models on port `8074`. To offer them to Zo Agents:

1. Create a model backend with this machine as its target, and leave out `models` so Zo reads them from Subway:

   ```json
   {
     "display_name": "Subway",
     "target": {"kind": "machine", "machine_id": "res_REPLACE", "port": 8074, "base_path": "/v1"},
     "protocols": {"text": "openai.chat_completions"}
   }
   ```

2. Run `zo.model_backend.check_liveness` on it. Your routes appear in its list of models.
3. Set any Agent's model to `backend:<model backend ID>/<route ID>`, or pick the route in Zo.
4. Add `"modelBackend": "<model backend ID>"` to `/etc/subway/config.json` and restart Subway. New and deleted routes then reach Zo's list by themselves.

The Agent stays a normal Zo Agent. Zo keeps its conversation and runs its tools, so you can change its route at any time.

Do not give an Agent that uses a route access to the Subway machine or service account, unless you accept that it could change the thing it runs on.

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
- Routes are in `/var/lib/subway/subway.db`. `models.log` beside it shows which stop took each step an agent asked for, and never what was said.
