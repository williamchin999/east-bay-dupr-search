# Rally Rating Lookup

An independent web app to look a pickleball player up by name or DUPR id and
see their doubles and singles ratings, whether each rating is provisional,
its reliability score, win and loss record, a rating over time chart, and
match history. It is not affiliated with or endorsed by DUPR, and it does not
use the DUPR logo.

The search box works like Google's: start typing and you get instant
suggestions from a bundled snapshot of two Pickleheads groups (1,338
players), with the rating and groups shown for each name. Full searches also
query the DUPR API when live credentials are configured.

## Project layout

```
rally_rating_lookup/
  README.md                  this file
  src/
    server.py                the whole backend: stdlib only proxy and
                             static file server, all API modes in one file
    static/index.html        the whole frontend, no build step
  data/
    pickleheads_players.json static Pickleheads group snapshot that powers
                             the instant suggestion search
  scripts/
    run_live.py              start with real data: asks for credentials in
                             the console, keeps them in memory only
    run_live.bat             Windows double click version of the launcher
  deploy/
    DEPLOY.md                the full deployment guide
    render.yaml              Render blueprint (build and start commands)
    Procfile                 start command for Procfile based platforms
    Dockerfile               container image (build from the repo root)
    Dockerfile.dockerignore  what stays out of the container image
    fly.toml                 Fly.io app config
    requirements.txt         empty on purpose: the app uses only the
                             Python standard library; the file exists so
                             hosting platforms detect a Python app
  docs/
    API_ENDPOINTS.md         the endpoint map the app was built against
    dupr_partner_openapi.json  the official partner API spec, fetched live
                             from DUPR production on 2026-10-27
    DUPR_HANDOFF.md          project status, decisions and open items
  tests/
    test_server.py           offline tests for the normalisation layer
    test_local_search.py     offline tests for the local index and ranking
    test_app_smoke.py        boots the real app over HTTP and proves it
                             loads its players (at least 100), serves 50
                             random players, and finds William by search
```

## Run it in a terminal

You need Python 3.10 or newer and nothing else: there are no packages to
install. Get the code and step into the folder first:

```bash
git clone https://github.com/williamchin999/rally_rating_lookup.git
cd rally_rating_lookup
```

### Local mode (no credentials, Pickleheads snapshot)

```bash
python src/server.py
```

Then open http://localhost:8000 in a browser. The home page shows 50
random players from your Pickleheads groups; click any of them to open
their snapshot profile, hit Shuffle for a different 50, or type a name
(for example William) and pick a suggestion. With no credentials set the
Pickleheads snapshot is the data source for the whole app: there is no
fictional sample data. Leave the terminal window open while you use the
site; Ctrl+C stops the server.

Quick checks from a second terminal while it runs:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/mode
curl "http://localhost:8000/api/suggest?q=will"
```

`/api/mode` should answer `"mode": "local"` and report 1,338 local players.
The server also prints a snapshot line at startup ("Pickleheads snapshot:
1,338 players loaded from ..."). If the data file is missing or unreadable
the server still starts, but it prints a WARNING naming the file and the
error, the mode endpoint reports localPlayers 0 with the same error, and
the page shows the warning instead of silently coming up empty. Search
and the random list are empty in that state by design; fix the file
(most often: pull the repo again so data/pickleheads_players.json is
complete) and restart.

### Live mode with real DUPR data

Easiest, recommended: the launcher asks for your credentials in the
console, keeps them only while the server runs, and stores nothing:

```bash
python3 scripts/run_live.py
# Windows: double click scripts/run_live.bat
```

Pick 1 for an ordinary DUPR account login (email and password), or 2 for
partner API credentials (Client Key and Client Secret) issued by DUPR.
Note: if your DUPR account only signs in with Google or Apple, set a
password on the account first, because the API login needs one.

Or set the variables yourself and start the server directly. Partner API
(official):

```bash
DUPR_CLIENT_KEY=... DUPR_CLIENT_SECRET=... python3 src/server.py
# UAT instead of production: add DUPR_ENV=uat
```

Consumer API (unofficial, uses your own DUPR account login; undocumented
and can change):

```bash
DUPR_EMAIL=you@example.com DUPR_PASSWORD=... python3 src/server.py
# or: DUPR_TOKEN=<bearer token> python3 src/server.py
```

Real data cannot be fetched without one of those credentials: every DUPR
API route, including the public looking ones, answers 401 without one.
Credentials are read from the environment only. Nothing is hard coded,
logged, or sent to the browser; the browser only ever talks to this server.

### Optional settings

* `PORT` (default 8000): `PORT=9000 python3 src/server.py`
* `HOST` (default 127.0.0.1 locally): hosting platforms set `HOST=0.0.0.0`.
* `DUPR_VERSION` (default v1.0), `DUPR_PARTNER_BASE`, `DUPR_BASE_URL`
  (consumer base override).

## How to deploy

The full guide is `deploy/DEPLOY.md`. The short version:

The app cannot go on a static host (GitHub Pages, a plain Netlify or
Vercel site, an S3 bucket), because the Python server has to run next to
the page: it holds the credentials and proxies the API calls browsers are
not allowed to make directly. Every host needs the same two settings, and
the files in `deploy/` already set them: `HOST=0.0.0.0`, and a `PORT`
assigned by the platform (the server reads it). Credentials for live data
go in the platform's environment variables, never in the code or the repo.
With no credentials set, a deployed site runs in local mode on the
Pickleheads snapshot, which is safe to share; a live mode site spends your own DUPR quota on every visitor's
lookups, so share those URLs with care.

* Render (easiest, has a free tier): push this repo to GitHub, then on
  render.com create a Web Service from it and point Render at
  `deploy/render.yaml` as the blueprint path. It sets build command
  `pip install -r deploy/requirements.txt` (a no-op), start command
  `python3 src/server.py`, health check `/health`, and `HOST=0.0.0.0`.
  Add credential variables under Environment for live data. Free services
  spin down after 15 idle minutes and take about a minute to wake.
* Railway: New Project from the GitHub repo, then use the start command
  from `deploy/Procfile` (`HOST=0.0.0.0 python3 src/server.py`); if the
  platform wants a Procfile at the repo root, copy `deploy/Procfile`
  there. Generate a domain under Settings, Networking.
* Fly.io or any Docker host, from the repo root:

  ```bash
  docker build -f deploy/Dockerfile -t rally-rating-lookup .
  docker run -p 8000:8000 rally-rating-lookup
  ```

  For Fly itself: edit the app name in `deploy/fly.toml`, then
  `fly launch --no-deploy -c deploy/fly.toml` and
  `fly deploy -c deploy/fly.toml`.
* Your own server or VPS: copy the repo over, run
  `HOST=0.0.0.0 python3 src/server.py` under systemd, and put Caddy or
  Nginx in front for HTTPS. The exact unit file and Caddy block are in
  `deploy/DEPLOY.md`.

After any deploy, check `<your URL>/health` (should return ok),
`<your URL>/api/mode` (should show the mode you intended), then search a
player on the home page.

## What works in each mode

* Search by name: yes in all three modes, and the instant suggestions from
  the Pickleheads snapshot work in every mode, even fully offline. If a
  search returns one player, or an exact DUPR id match, the app opens that
  player directly; otherwise it lists DUPR results plus a "From your
  Pickleheads groups" section.
* Player page: ratings with provisional and reliability display, career
  high, win and loss record when the API provides `performance`, a rating
  over time chart with a Week and Month toggle, match history, and a raw
  response viewer. In local mode a player page is the snapshot profile:
  their rating in each of your groups.
* Home page: a dashboard layout modelled on the DUPR Search Players
  screen. Full page blue gradient, a white pill top bar, a left nav, a
  centre column of white player cards (avatar initials, name and
  rating, group and role lines), and a right hand Filters column with
  Apply and Clear All: group, a DUPR Rating range on sliders, rating
  status and role as segmented pill controls, and sort order, served
  by `GET /api/browse` with the group choices coming from the snapshot
  itself. The rating range is a single slider with two thumbs, profiles
  open in the blue gradient panel, and search results replace only the
  player list so the search box stays on screen. The list starts as 50 random players, reshuffled on every
  load or with the Shuffle button, each opening its snapshot profile
  as a white card. Everything is in normal flow, so nothing overlaps
  at any window width.
* Match history: consumer mode returns teams, games and winners; partner
  mode returns one entry per match with the rating change and the post
  match rating, because that is all the partner match search entry
  contains.
* Rating over time chart: partner mode uses the official rating history
  endpoint; consumer mode tries the rating history call best effort and
  hides the chart if it is unavailable; local mode has no chart, because
  the snapshot carries a single rating per player and no history.
* Errors: 401, 403, 404, 417, 429 and 503 responses from DUPR are turned
  into plain messages. A 401 or 403 triggers one automatic re-login or
  token refresh before the error is shown.

## The Pickleheads snapshot

`data/pickleheads_players.json` is a static snapshot scraped from
pickleheads.com on 2026-10-27: the two groups on William's account
(East Bay Advanced series (EBAS), 200 members, and Fremont DUPR Club,
1,309 members), 1,509 member entries covering 1,338 unique player names,
each with the single rating Pickleheads displays on the member card.

Ranking for suggestions is exact match, then name prefix, then per word
prefix, then substring, with higher ratings first inside a tier. So a
single letter like W shows names starting with W first, then names with
a word starting with W, then names that only contain a W somewhere.
Below those sit the lazy tiers that power the auto correct behaviour: a
nickname tier (Bill finds William, Mike finds Michael, Liz finds
Elizabeth, in both directions), a letter subsequence tier, and a fuzzy
tier that tolerates typos (Billiam finds William, Willaim finds
William). Real Bills still outrank Williams for the search "bill":
exact and prefix matches always beat the lazy tiers. Endpoints: `GET /api/suggest?q=` for
suggestions, `GET /api/random?count=50` for the random home page list,
and `GET /api/local/player?name=` for one player's aggregated
local profile. The snapshot never updates itself, and its ratings are
always labelled as Pickleheads data, never as live DUPR API data. The full
scrape also lives outside the app as SQLite, JSON and CSV in
`~/workspace/your_files/pickleheads_dupr_database/`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

33 tests cover the normalisation layer, the local index, aggregation
and ranking (including the single letter ordering, the nickname tier and
typo tolerance), the browse filters behind the Advanced filters panel,
plus HTTP smoke tests that boot the real app and assert
it loads at least 100 players, returns 50 random players, and finds
William through both suggestions and full search. No network and no
credentials needed.

## Still needs a real account to verify

Local mode is fully tested. Live mode is built against the real, fetched
partner OpenAPI document and the two published consumer clients; its
plumbing was verified against the real servers with test credentials
(DUPR answered with its real invalid credentials errors), but no
successful live lookup has been run, so the first live run may surface
permission differences (partner scopes are granted per key, and a 403
from the details endpoint falls back to the plain user call and then to
batch). If a live response shape differs from the spec, the raw response
viewer on the player page shows the exact payload to compare against
`docs/API_ENDPOINTS.md`. Getting partner credentials: there is no self
service signup; DUPR issues a Client Key and Client Secret to partners
under an agreement, via DUPR support (support@mydupr.com).
