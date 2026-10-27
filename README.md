# Rally Rating Lookup

An independent web app to look a pickleball player up by name or DUPR id and
see their doubles and singles ratings, whether each rating is provisional,
its reliability score, win and loss record, a rating over time chart, and
match history. It is not affiliated with or endorsed by DUPR, and it does not
copy DUPR branding or layout.

## Run it

Demo mode, no credentials, fictional players:

```bash
cd rally_rating_lookup
python3 server.py
# open http://localhost:8000 and try: Avery, Jordan, Riley, or 1001
```

Live, official partner API (needs a partner Client Key and Client Secret
issued by DUPR):

```bash
DUPR_CLIENT_KEY=... DUPR_CLIENT_SECRET=... python3 server.py
# UAT instead of production: add DUPR_ENV=uat
```

Live, unofficial consumer API (uses your own DUPR account login; the API is
undocumented and can change):

```bash
DUPR_EMAIL=you@example.com DUPR_PASSWORD=... python3 server.py
# or: DUPR_TOKEN=<bearer token> python3 server.py
```

Optional settings: `PORT` (default 8000), `DUPR_VERSION` (default v1.0),
`DUPR_PARTNER_BASE`, `DUPR_BASE_URL` (consumer base override).

Easier live start, recommended: run `python3 run_live.py` (or double click
`run_live.bat` on Windows). It asks for your DUPR account login or your
partner credentials in the console, keeps them only while the server runs,
and stores nothing. Real data cannot be fetched without one of those
credentials: every DUPR API route, including the public looking ones, answers
401 without one. If your DUPR account only signs in with Google or Apple, set
a password on the account first, because the API login needs one.

Credentials are read from the environment only. Nothing is hard coded, logged,
or sent to the browser; the browser only ever talks to this server.

## Deploy it on a website

See `DEPLOY.md`. In short: it needs a host that runs a Python process (it
cannot go on a static host), the deploy files in this folder (`render.yaml`,
`Procfile`, `Dockerfile`, `fly.toml`) cover Render, Railway, Fly.io and any
Docker host, and credentials belong in the platform's environment variables.
The server reads a `HOST` variable and only listens on all interfaces when a
deploy file sets `HOST=0.0.0.0`; local runs stay on 127.0.0.1.

## What works in each mode

* Search by name: yes in all three modes. In demo mode it searches the three
  fictional players. If a search returns one player, or an exact DUPR id
  match, the app opens that player directly; otherwise it lists the results.
* Player page: ratings with provisional and reliability display, win and loss
  record when the API provides `performance`, raw response viewer.
* Match history: consumer mode returns teams, games and winners; partner mode
  returns one entry per match with the rating change and the post match
  rating, because that is all the partner match search entry contains.
* Rating over time chart: partner mode uses the official rating history
  endpoint; consumer mode tries the rating history call best effort and hides
  the chart if it is unavailable; demo mode uses the sample series.
* Errors: 401, 403, 404, 417, 429 and 503 responses from DUPR are turned into
  plain messages. A 401 or 403 triggers one automatic re-login or token
  refresh before the error is shown.

## Pickleheads group snapshot and instant search

`data/pickleheads_players.json` is a static snapshot scraped from
pickleheads.com on 2026-10-27: the two groups on William's account
(East Bay Advanced series (EBAS), 200 members, and Fremont DUPR Club,
1,309 members), 1,509 member entries covering 1,338 unique player names,
each with the single rating Pickleheads displays on the member card.

It powers a Google style search box: as you type, the app calls
`GET /api/suggest?q=` and shows ranked suggestions with match highlighting,
rating badges and group names, with arrow key and Enter navigation. Ranking
is exact match, then name prefix, then per word prefix, then substring,
then a loose subsequence match, with higher ratings first inside a tier.
Selecting a Pickleheads suggestion opens a local profile served by
`GET /api/local/player?name=`, and full searches show a "From your
Pickleheads groups" section next to the DUPR results. The snapshot never
updates itself, it works in every mode including fully offline, and its
ratings are labelled as Pickleheads data rather than live DUPR API data.
The full scrape also lives outside the app as SQLite, JSON and CSV in
`~/workspace/your_files/pickleheads_dupr_database/`.

## Layout

* `server.py` — stdlib only proxy and static server, all API flavours and
  normalisation in one file.
* `static/index.html` — the whole UI, no build step, no external assets.
* `API_ENDPOINTS.md` — the endpoint map this was built against, with the exact
  request and response fields, and where each fact came from.
* `dupr_partner_openapi.json` — the official partner OpenAPI document,
  fetched live from DUPR production on 2026-10-27, kept for reference.
* `data/pickleheads_players.json` — the static Pickleheads group snapshot
  behind the instant suggestion search (see the section above).
* `tests/test_server.py` — offline tests for the normalisation layer.
* `tests/test_local_search.py` — offline tests for the local index,
  aggregation and ranking.
* `DEPLOY.md` plus `render.yaml`, `Procfile`, `Dockerfile`, `fly.toml` and an
  empty `requirements.txt` — everything needed to put the app on a public URL.

## Tests

```bash
python3 -m unittest discover -s tests -v
python3 server.py &  # then check http://localhost:8000/api/mode
```

## Still needs a real account to verify

Demo mode is fully tested. Live mode is built against the real, fetched
partner OpenAPI document and the two published consumer clients, but no live
call has been made with real credentials, so the first live run may surface
permission differences (partner scopes are granted per key, and a 403 from
the details endpoint falls back to the plain user call and then to batch).
If a live response shape differs from the spec, the raw response viewer on
the player page shows the exact payload to compare against `API_ENDPOINTS.md`.
