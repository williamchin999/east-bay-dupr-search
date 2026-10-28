# Handoff: Rally Rating Lookup (DUPR player lookup tool)

Updated: 2026-10-27 (supersedes the 2026-10-27 morning version; every item
that version listed as still to do is resolved below except a live run with
real credentials)

## Goal
A web app where you enter a player and see: player name, ratings (doubles and
singles), provisional rating status, reliability score, and match history.

## Repository
https://github.com/williamchin999/rally_rating_lookup (PRIVATE, branch main)
Local copy: `~/workspace/your_files/rally_rating_lookup/`

## Update, 2026-10-27 (later): Pickleheads data and Google style search
- William had his Pickleheads groups scraped the same day (East Bay
  Advanced series (EBAS) 200 members, Fremont DUPR Club 1,309 members;
  static database kept outside the app in
  `~/workspace/your_files/pickleheads_dupr_database/`).
- The scrape is now bundled into the app as `data/pickleheads_players.json`
  (1,509 entries, 1,338 unique names) and powers an instant suggestion
  search: `GET /api/suggest` ranks matches (exact, prefix, per word
  prefix, substring, subsequence; higher rating first inside a tier), the
  search box shows a Google style dropdown with highlighting, rating
  badges and arrow key navigation, `GET /api/local/player?name=` serves an
  aggregated local profile, and full searches add a "From your Pickleheads
  groups" section beside the DUPR results. 18 unit tests pass, including 8
  for the local index and ranking. Verified live in demo mode: "will"
  suggests William C. (4.05, both groups) first, "steve l" suggests Steve
  L. (4.96) first.
- Pickleheads shows one rating per member card, so local profiles are
  labelled as Pickleheads snapshot data, never split into doubles and
  singles and never presented as live DUPR API data.

## Update, 2026-10-28 (latest): compact search boxes, no Pickleheads wording, white profile
- Search results render as compact quarter width boxes, four across
  (minmax(0,1fr) tracks so the long group line cannot force the
  columns wide; it truncates with an ellipsis). The home and filtered
  lists keep the full width rows, and the group count line is gone
  from the cards.
- Every Pickleheads reference is out of the app UI: the hint, titles,
  mode text, footer, profile and error strings now say your groups or
  the local snapshot. A smoke assertion keeps the word out.
- The snapshot profile is a white card in the same style as the rest
  of the UI, capped at 500px. The search button uses an inline SVG
  magnifier in the UI colours instead of the emoji.
- Verified in headless Chromium: a search result card measures under
  a third of the grid width and the profile opens as the white card.
  36 tests pass.

## Update, 2026-10-28: sidebar removed, grid and slider restored after a bad edit
- The 4b07528 search edit replaced too wide a span of the page script
  and silently deleted the card builders, the random loader, the
  filter logic, the slider logic and the results observer; profiles
  and the slider stopped working. All of it is restored verbatim, and
  the smoke test now asserts those function names are present in the
  served page so a repeat fails the suite loudly.
- The left sidebar is removed at William's request; the layout is
  two columns (players, filters).

## Update, 2026-10-28: search grid, no auto entry, custom slider
- Full search renders into the main profile grid (renderSearchResults)
  instead of a separate results pane, and /api/search now returns up
  to 500 local matches so the lazy tiers all show: for w that is 84
  players, names starting with w first, then word starts, then names
  containing w, then nickname and similarity matches (billiam finds
  William C. first). Typing a DUPR id still opens that profile.
- Enter no longer auto opens the first suggestion: suggestions start
  unselected (sugSel -1) and Enter only opens a profile after the
  user arrows onto a row; otherwise Enter runs the search.
- The rating slider was rebuilt as a custom control (div track fill
  plus two draggable thumb divs with pointer and keyboard support,
  state in rsLo and rsHi). The two overlaid native range inputs are
  gone, so no native track can show beside the thumbs. 35 tests pass.

## Update, 2026-10-28: autocomplete tiers, white dropdown, slider track, search result cards
- suggest() now mixes the lazy tiers in the dropdown (up to five name
  starts, then word starts, then contains, then nickname and typo
  tiers, with backfill) so a single letter w shows the Williams and
  Waynes first and still reaches names that only contain a w. Full
  search keeps the pure tier order. 34 tests pass.
- The suggestion dropdown is fixed white with dark text in both
  colour schemes; it previously used the theme card colour, which is
  near black under a dark OS theme.
- The rating slider track outside the two thumbs is transparent; only
  the filled segment between the thumbs shows.
- Search results render as the same white player cards as the home
  list (one shared playerCard builder, plus a liveCard for DUPR API
  hits) under white section headings, instead of plain text rows
  inside a card.

## Update, 2026-10-28: roles out, one rating slider, old profile style, search fixed
- The Role filter and the role labels on cards and the profile are
  removed. The filters column is now Group, DUPR Rating, Rating status
  and Sort.
- The two rating sliders became one slider with two thumbs on a single
  track, a filled segment between them and a live readout; the thumbs
  clamp so minimum never passes maximum.
- The snapshot profile is back to the old style: the blue gradient
  panel with the big rating block and group chips, same as the live
  DUPR profile.
- Search fix: in the dashboard rebuild the search form sat inside the
  area the page hides when results open, so searching replaced the
  whole page including the search box, and the layout grid class also
  defeated the hidden flag. The results area now lives in the centre
  column above the player list, and only the list hides when results
  or a profile open; the search box, nav and filters stay on screen.

## Update, 2026-10-28: page rebuilt to match the DUPR Search Players screen
- William supplied a screenshot of the DUPR dashboard Search Players
  page and asked for the Advanced filter and the profiles to match it,
  and to commit when done. Built on his d98bc0a (body gradient, filter
  icon in the hero, absolute positioned dropdown panel).
- The page is now a dashboard layout in normal flow: full page blue
  gradient (dark navy at the left to bright blue at the right), a white
  pill top bar with the app name and mode, a left nav (Home, Players,
  Filters, all wired to real actions), a centre column headed Search
  Players with the search pill, filter toggle and Shuffle in one row,
  and a right hand Filters column. His absolute positioned dropdown
  panel is gone; the filters column cannot overlap anything.
- Player list items are white cards in the screenshot shape: avatar
  initials in a light blue circle, name with the rating beside it,
  group line, role and group count line, chevron tile at the right.
  The snapshot profile is a white card in the same language; search
  results and messages also render in white cards. local_payload now
  includes each player's sections so cards can show Leader or Member.
- Filters column follows the screenshot: Filters header with Apply and
  Clear All text actions, Group as a white pill select, DUPR Rating as
  minimum and maximum sliders with a live range readout and tick
  labels, Rating status and Role as segmented pill controls (Anybody,
  Rated, No rating and Everyone, Leaders, Members, echoing the Gender
  control), Sort as a white pill select. Fields the snapshot does not
  carry (location, distance, gender, age, doubles versus singles) were
  not faked. 33 tests pass; smoke assertions updated to the new shell.

## Update, 2026-10-28 (later): Advanced filters and the front page gradient
- Built on William's refactor commit 3527f89 (server split into config,
  dupr, local, normalise and handlers modules; app renamed East Bay Dupr
  Search; accent colours updated to #0082f3 and #00a3e0). His changes
  were pulled and kept as the base.
- The front page now opens with a hero panel carrying the same blue
  gradient as the profile (linear, #0082f3 to #0056b3 to #003d80), with
  the title and search box inside it in white.
- An Advanced filters panel sits above the player grid: Group (choices
  loaded from /api/mode localGroups), Rating range (min to max), Rating
  status, Role (leader or member) and Sort, with Apply and Clear and a
  match count. It is served by GET /api/browse backed by
  browse_players() in src/local.py. Layout is a strict CSS grid: label
  over a uniform 44px control, three columns collapsing to two at
  720px and one at 480px, no absolute positioning, so fields cannot
  overlap. While filters are active the grid shows the first 50 matches
  and the Shuffle button hides; Clear returns to the random 50.
- 33 tests pass, including browse filter and sort unit tests and a
  smoke test for /api/browse and the new markup.

## Update, 2026-10-28: loud data loading, lazy matching, smoke tests
- William reported an empty search ("William" found nobody), an empty
  random list and the no DUPR ids error on his machine. Cause: the
  snapshot loader swallowed every exception and returned an empty
  index, so a missing or unreadable data file looked exactly like that.
  The loader now keeps the error: startup prints the loaded player
  count or a WARNING naming the file and the error, /api/mode reports
  localFile and localError, and the page warns when 0 players loaded.
  His remaining step is to check that line after pulling; the file in
  the repo is complete (1,338 players verified).
- tests/test_app_smoke.py boots the real app over HTTP and asserts at
  least 100 players load, /api/random returns 50 people, and William is
  found by suggest and search. 30 tests pass in total.
- Search order made explicit for single letters (starts with, then a
  word starting with, then contains) with a regression test, and lazy
  matching added: a nickname alias tier (Bill finds William, both
  directions, about 120 pairs) and a fuzzy typo tier (Billiam and
  Willaim both find William). Exact and prefix matches always outrank
  the lazy tiers. Vector search was considered and rejected for 1,338
  short names: it would need an embeddings model or API and is worse
  at exact name spelling than the tiered matcher.

## Update, 2026-10-27 (latest): home page random 50, demo data removed
- At William's direction the fictional demo dataset is gone from the
  server entirely (DEMO, DEMO_HISTORY, DEMO_RATING_HISTORY and
  demo_search deleted). With no credentials the server now runs in
  "local" mode: search, suggestions, profiles and the new random list
  all come from the Pickleheads snapshot, and the DUPR id endpoints
  answer a plain 404 explaining that. Live partner and consumer modes
  are unchanged.
- New endpoint GET /api/random?count=50 returns a random sample of
  distinct snapshot players. The home page shows 50 random players on
  load with a Shuffle button; clicking one opens the snapshot profile,
  and the section hides while search results or a profile are on
  screen. 21 tests pass, including random sampling and a check that
  suggestions come only from the snapshot.

## Update, 2026-10-27 (later still): repo reorganized into folders
- Layout is now `src/` (server.py, static/), `data/`, `scripts/`
  (run_live launcher), `deploy/` (DEPLOY.md, render.yaml, Procfile,
  Dockerfile, Dockerfile.dockerignore, fly.toml, requirements.txt),
  `docs/` (this handoff, API_ENDPOINTS.md, the partner OpenAPI spec) and
  `tests/`. README.md was rewritten with full terminal run instructions
  (demo, launcher, partner and consumer env var starts, health checks)
  and a deploy section per platform with exact commands; every path
  reference in code, tests, launchers and deploy configs was updated.
  18 tests pass; the server and the launcher were both boot checked from
  their new locations.

## Status
- DONE: demo mode end to end (search, player, history, rating history, 404s),
  10 unit tests passing, JavaScript syntax checked, page served and verified.
- DONE: API research. The official partner OpenAPI document is fetchable as
  plain JSON from production and UAT (the Swagger UI pages are the rendered
  part, the spec itself is not blocked). Full production spec saved in the
  repo as `docs/dupr_partner_openapi.json`. Endpoint map with exact fields
  is in `docs/API_ENDPOINTS.md`.
- DONE: live mode plumbing verified against the real servers with fake
  credentials: partner token call returned the real "Invalid credentials"
  error, consumer calls returned "Invalid token" and, through the live
  launcher, "Email or password is incorrect" (403) from the real login
  endpoint. The code paths work up to the credential check.
- NOT DONE: a successful live lookup. No real credential has been provided
  yet (nothing is saved in the Secure Vault, and William has not said he has
  partner credentials). To finish this, run `scripts/run_live.py` on a machine with
  a real DUPR account login or partner keys, search a real player, and
  compare the raw response viewer against `docs/API_ENDPOINTS.md`.

## Decisions made (including two changes William asked for on 2026-10-27)
- Name stays "Rally Rating Lookup" with the "not affiliated with DUPR"
  disclaimer, and the DUPR logo is not used.
- CHANGED: William asked for the profile to match the DUPR UI, superseding
  the original "do not copy colors or layout" decision for the profile. The
  profile now follows the DUPR dashboard profile and Performance views
  (checked against DUPR's own published product screenshots): blue gradient
  panel, round avatar, name with location/gender/age line, Share pill and
  ID chip with a working Copy button, Doubles/Singles selector showing the
  rating in three decimals with a provisional asterisk, Career High,
  reliability bar, Wins/Losses/Win Rate rows, Week/Month segmented toggle
  over a white line rating history chart.
- CHANGED: delivery is the GitHub repo above, not a zip (William: "dont send
  me the zip"). The old zip in `~/workspace/your_files/` was deleted.
- Python stdlib proxy server plus a single static page, because the DUPR APIs
  block browser calls (CORS) and need credentials that must not ship to the
  browser. No dependencies.

## API knowledge (final, verified)
Official Partner API, base production `https://prod.mydupr.com/api`, UAT
`https://uat.mydupr.com/api`:
- Auth: `POST /auth/{version}/token`, header
  `x-authorization: base64(ClientKey:ClientSecret)`, returns `{token, expiry}`
  in the standard wrapper; Bearer JWT valid 1 hour.
- Search: `POST /user/{version}/search` body `{query, offset, limit}` (limit
  max 100) returns wrapper with `result.{total, offset, limit, hits}`.
- Player: `GET /user/{version}/{id}/details`, fallback `GET /user/{version}/{id}`,
  fallback `POST /user/{version}/batch` with `{duprIds}`.
- Provisional: `POST /user/{version}/provisional_rating` body `{duprId}`
  returns `{singlesRating, doublesRating, coach}`; merged when the detail
  response lacks `provisionalRatings`.
- Match history: `POST /match/history/search` body, all fields required,
  `{duprId, startDate, endDate (epoch seconds), eventFormat, offset, limit}`;
  entries have rating change and pre/post ratings and NO teams or scores.
  Response may be `{results}` (schema) or `{hits, totalHits}` (docs example);
  both are handled.
- Rating history: `POST /history?duprId=&offset=&limit=`, no body.
- There is NO PlayerRatingResponse schema and NO reliability endpoint. The
  real rating object is `ExternalUserRatingResponse`: `singles`, `doubles`
  (strings, "NR" when unrated), `isSinglesReliable`, `isDoublesReliable`,
  `singlesReliabilityScore`, `doublesReliabilityScore`, `provisionalRatings`,
  `singlesHalfLife`, `doublesHalfLife`. `performance` is per format
  `{win, loss, total}`; career high lives at `metrics.statistics.<format>.careerHigh`.

Unofficial consumer API, base `https://api.dupr.gg` (from
github.com/pkshiu/duprly and github.com/offsetkeyz/dupr-api-client):
- Login: `POST /auth/v1.0/login/` body `{email, password}` returns
  `result.accessToken`.
- Player: `GET /player/v1.0/{id}`; ratings nested under `result.ratings` with
  fields `doubles`, `singles`, `doublesVerified`, `singlesVerified`,
  `doublesProvisional`, `singlesProvisional` (no `is` prefix). Display rule:
  a non provisional rating shows its verified value when one exists.
- Search (the endpoint the first handoff was missing):
  `POST /player/v1.0/search` body `{query, limit, offset,
  includeUnclaimedPlayers, filter}`; limit capped at 25.
- Match history: `GET /player/v1.0/{id}/history?limit=&offset=` returns
  `result.{total, offset, limit, hits}`; hits have `teams` of
  `{player1, player2, game1, game2, game3, winner}`.
- Public routes are NOT actually public from the open internet: both
  `api.dupr.gg` and `backend.mydupr.com` answer 401 "Please provide a valid
  API key" at the gateway. Real data always needs a credential.

Provisional resolution order in `normalise_player()` (src/server.py): explicit
consumer flag, then presence of a provisional rating for that format, then
`isReliable` being false, then, labelled as inferred in the UI only, the old
reliability under 60 heuristic. Ratings display with three decimals.

## Files (all in the repo)
- `src/server.py`: three modes picked from env vars: partner
  (`DUPR_CLIENT_KEY` + `DUPR_CLIENT_SECRET`), consumer (`DUPR_EMAIL` +
  `DUPR_PASSWORD` or `DUPR_TOKEN`), local (neither; the Pickleheads
  snapshot is the data source and there is no fictional demo data). Exposes `/api/mode`,
  `/api/search`, `/api/player/<id>`, `/api/player/<id>/history`,
  `/api/player/<id>/rating_history`, `/health`. Reads `HOST` (default
  127.0.0.1) and `PORT`.
- `src/static/index.html`: search, results list, DUPR style profile, match
  history, raw response viewer.
- `scripts/run_live.py` / `scripts/run_live.bat`: asks for credentials in the console on the
  user's own machine, keeps them in process memory only, stores nothing.
- The `deploy/` folder: `DEPLOY.md` plus `render.yaml`, `Procfile`,
  `Dockerfile`, `fly.toml`, `requirements.txt` (empty, stdlib only) and
  `Dockerfile.dockerignore`. Render is the recommended route
  (free tier spins down after 15 idle minutes). Credentials belong in the
  platform's environment variables. A public live mode site lets strangers
  spend your DUPR quota; share live URLs carefully.
- `docs/API_ENDPOINTS.md`, `docs/dupr_partner_openapi.json`,
  `tests/test_server.py`, `tests/test_local_search.py`.

## Remaining open items
1. Live verification with a real credential (see Status). If the DUPR
   account only signs in with Google or Apple, set a password on it first;
   the API login requires one.
2. Optional, not built: a shared access code and per visitor rate limiting
   before any public live deployment, and rating change subscriptions via
   the partner webhook endpoints.

## Notes
- Never commit or hard code credentials; env vars or `scripts/run_live.py` only.
- The GitHub MCP connector cannot create repos (403); use the gh CLI, which
  is logged in as williamchin999 with repo scope.
