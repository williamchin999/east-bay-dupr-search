# Deploying Rally Rating Lookup

## The one thing to understand first

This app cannot go on a static host (GitHub Pages, a Netlify or Vercel static
site, an S3 bucket). The page needs the Python server running next to it,
because the server holds the DUPR credentials and proxies the API calls that
browsers are not allowed to make directly. You need a host that runs a Python
process and gives it a public URL with HTTPS. That is all it needs: the app
uses only the Python standard library, stores nothing, and keeps no state
between requests.

Every host below wants the same two settings, and the deploy files in this
folder already set them:

* `HOST=0.0.0.0` — without this the process only listens on localhost and the
  deploy fails with "no open ports detected". (Local runs keep the safer
  `127.0.0.1` default.)
* `PORT` — assigned by the platform; `server.py` already reads it.

Credentials, when you want live data, go in the platform's environment
variables or secrets, never in the code, the repo, or the Docker image:

* Partner API: `DUPR_CLIENT_KEY` and `DUPR_CLIENT_SECRET`
* Consumer API: `DUPR_EMAIL` and `DUPR_PASSWORD`, or `DUPR_TOKEN`
* None set: the site runs in demo mode with the fictional players.

## Option A: Render (easiest, has a free tier)

1. Put this folder in a GitHub repository (the `gh` CLI works:
   `gh repo create rally_rating_lookup --private --source . --push`).
   The repo can even be public, since it contains no credentials, but private
   is the safer default.
2. On render.com: New, then Web Service, then connect that repository.
   Render reads `render.yaml` in the repo, which already sets the runtime,
   the build command (`pip install -r requirements.txt`, a no-op here), the
   start command (`python3 server.py`), the health check path (`/health`),
   and `HOST=0.0.0.0`. If you configure by hand instead, use those values.
3. For live data, add the credential variables under Environment. Skip this
   for a demo site.
4. Create the service. You get a URL like
   `https://rally-rating-lookup.onrender.com`, with HTTPS handled for you.
5. Check it: open `<your URL>/api/mode`. It should say `"mode": "demo"`, or
   `"partner"` / `"consumer"` if you set credentials. Then search a player.

Free tier notes (checked October 2026): a free web service spins down after
15 minutes with no traffic and takes about a minute to wake up on the next
visit, and a workspace gets 750 free instance hours a month. A paid Starter
instance (about $7 a month) stays awake. Later pushes to the repo redeploy
automatically.

Custom domain: Settings, Custom Domains, add your domain, then create the
CNAME record Render shows you at your DNS provider. HTTPS is automatic.

## Option B: Railway (same shape, usage based pricing)

1. Push the folder to GitHub as above.
2. On railway.com: New Project, Deploy from GitHub repo, pick the repo.
   Railway detects the Python app; the `Procfile` in this folder gives it the
   start command (`HOST=0.0.0.0 python3 server.py`) and Railway supplies
   `PORT` itself.
3. Add credential variables under the service's Variables tab if you want
   live data.
4. In Settings, Networking, choose Generate Domain to get a public
   `*.up.railway.app` URL with HTTPS. Custom domains work the same way as
   Render: add the domain, then the CNAME it shows you.
5. Verify with `/api/mode` as above.

Pricing (checked October 2026): new accounts get a one time $5 trial credit;
after that there is a small free plan and a Hobby plan at $5 a month with $5
of usage included. Expect roughly $5 to $10 a month for this app.

## Option C: Fly.io or any Docker host

The `Dockerfile` in this folder packages the app (Python 3.12, no
dependencies). It works on Fly.io, Google Cloud Run, a VPS, or your own
machine:

```bash
docker build -t rally-rating-lookup .
docker run -p 8000:8000 rally-rating-lookup            # demo mode
docker run -p 8000:8000 -e DUPR_TOKEN=... rally-rating-lookup   # live
```

Fly.io specifically:

1. Install `flyctl`, run `fly auth login`.
2. Edit `fly.toml`: change `app` to a name that is free on Fly (it becomes
   your `https://<name>.fly.dev` URL). The region is set to `sjc` (San Jose).
3. `fly launch --no-deploy` (accept the existing `fly.toml`), then set
   secrets if you want live data, for example
   `fly secrets set DUPR_CLIENT_KEY=... DUPR_CLIENT_SECRET=...`.
4. `fly deploy`. Verify with `https://<name>.fly.dev/api/mode`.

Fly no longer has a permanent free tier (checked October 2026), so expect a
small monthly bill; the config here scales to zero machines when idle, which
keeps it low, at the cost of a slower first visit.

## Option D: Your own server or VPS (full control, about $5 to $6 a month)

Cheapest predictable route if you are comfortable with a Linux box
(Hetzner, DigitalOcean, Lightsail, and similar all work):

1. Copy this folder to the server, install Python 3, then either run the
   Docker commands from Option C, or run the app directly under systemd:

```ini
# /etc/systemd/system/rally.service
[Unit]
Description=Rally Rating Lookup
After=network.target

[Service]
WorkingDirectory=/opt/rally_rating_lookup
Environment=HOST=127.0.0.1
Environment=PORT=8000
# Environment=DUPR_CLIENT_KEY=...
# Environment=DUPR_CLIENT_SECRET=...
ExecStart=/usr/bin/python3 server.py
Restart=on-failure
User=nobody

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now rally
```

2. Put Caddy in front for automatic HTTPS (one block in `/etc/caddy/Caddyfile`,
   with your real domain pointed at the server):

```
lookup.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

`sudo systemctl reload caddy` and the site is live with a certificate Caddy
obtains and renews itself. Nginx plus Certbot does the same job if you prefer
it; the app itself does not care what proxies for it.

## Read this before you share a live mode URL

Demo mode is safe to share with anyone. Live mode is different: the
credentials stay on the server and are never sent to visitors, but every
visitor's lookups run against your DUPR account, so strangers can burn your
partner API quota or your consumer account's rate limits, and DUPR may treat
heavy third party traffic from your key as your traffic. Sensible defaults:

* Share a demo mode site freely.
* Share a live mode site only with people you mean to give lookups to, or put
  the host's own access controls in front of it.
* If you want a public live site later, ask for a version with a shared
  access code and per visitor rate limiting before you publish the URL.

## After any deploy

1. `<URL>/health` returns `{"status": "ok", ...}`.
2. `<URL>/api/mode` shows the mode you intended.
3. Search for a player on the home page (a demo name in demo mode) and open a
   result, and confirm the match history renders.
4. If it fails, read the platform's runtime logs first; the app prints its
   mode and listening address on startup, and DUPR error responses are passed
   through as plain messages on the player page.
