# DUPR API endpoints used by Rally Rating Lookup

Researched and verified on 2026-10-27. The official OpenAPI document is
fetchable as plain JSON (it is not blocked; the Swagger UI pages are the
JavaScript rendered part). The full production document ships in this docs folder
as `dupr_partner_openapi.json`.

Sources:

* Official partner spec, production: https://prod.mydupr.com/api/v3/api-docs/DUPR%20Partner%20APIs
* Official partner spec, UAT: https://uat.mydupr.com/api/v3/api-docs/DUPR%20Partner%20APIs
* Unofficial consumer client: https://raw.githubusercontent.com/pkshiu/duprly/main/dupr_client.py and `dupr_db.py` / `dupr_resources.py` in the same repo
* Consumer search shape: https://raw.githubusercontent.com/offsetkeyz/dupr-api-client/main/dupr_api/api/players.py

## Official Partner API

Base URLs: production `https://prod.mydupr.com/api`, UAT `https://uat.mydupr.com/api`.
Version segment used below is `v1.0`. All responses use the wrapper
`{status, message, result}` on most endpoints, and errors use
`{status: "FAILURE", message: "..."}` plus an `X-Request-Id` header.

Auth:

* `POST /auth/{version}/token`
  Header `x-authorization: base64(ClientKey:ClientSecret)`, no body.
  Returns `{token, expiry}` inside the wrapper. Token is a Bearer JWT, valid
  1 hour, stateless, cacheable. Every other call sends
  `Authorization: Bearer <token>`.

Endpoints this app uses:

* `POST /user/{version}/search` (scope USER::SEARCH)
  Body `ExternalSearchRequest`: `{query, offset, limit}` are required, plus an
  optional `filters` object (`gender`, `location` with latitude/longitude/radius,
  `rating`, `age`). `limit` max 100.
  Returns a wrapper whose `result` is `PageExternalUserResponse`:
  `{offset, limit, total, hits: [ExternalUserResponse], hasMore, hasPrevious, empty}`.
* `GET /user/{version}/{id}/details` then `GET /user/{version}/{id}`,
  with `POST /user/{version}/batch` (body `{duprIds: [...]}`) as a fallback.
  Detail responses are `ExternalUserDetailResponse` / `ExternalUserExtendedDetailResponse`:
  `{id, fullName, firstName, lastName, ratings, performance, metrics}`.
* `POST /user/{version}/provisional_rating` (scope RATING::VIEW)
  Body `{duprId}`. Returns `ProvisionalRating`: `{singlesRating, doublesRating, coach}`.
  Called best effort and merged in when the detail response has no
  `provisionalRatings` block.
* `POST /match/history/search` (scope MATCH::SEARCH)
  Body `ExternalMatchSearchRequest`, all fields required:
  `{duprId, startDate, endDate, eventFormat, offset, limit}`, dates in epoch
  seconds, `eventFormat` a list such as `["SINGLES", "DOUBLES"]`.
  Response schema is `{results: [ExternalMatchSearchEntry]}`. Note the docs
  example instead shows `{hits, totalHits, page, pageSize}`; the server accepts
  both. An entry is `{matchId, matchDate, matchFormat, rating, externalId, displayString}`
  where `rating` is `{preSinglesRating, preDoublesRating, postSinglesRating,
  postDoublesRating, singlesRatingChange, doublesRatingChange}`. There are no
  teams or scores in the partner match entry.
* `POST /history?duprId=&offset=&limit=` (no body, no version segment)
  Returns `{results: [ExternalPlayerRatingHistory]}` with entries
  `{matchId, singles, doubles, created, modified, adminAdjusted}`. The docs
  example for this operation also shows `matchDate`, `matchFormat` and pre/post
  rating fields; the server normaliser reads both sets of names.

### The rating object (this replaces the old PlayerRatingResponse guess)

There is no schema named PlayerRatingResponse in the partner spec. The real
object is `ExternalUserRatingResponse`, nested under `ratings`:

* `singles`, `doubles`: strings, for example `"4.125"`; unrated is `"NR"`.
* `isSinglesReliable`, `isDoublesReliable`: booleans.
* `singlesReliabilityScore`, `doublesReliabilityScore`: numbers.
* `provisionalRatings`: a `ProvisionalRating` object or absent.
* `singlesHalfLife`, `doublesHalfLife`: numbers or absent.

So there is no `isDoublesProvisional` flag in the partner API, and no separate
reliability endpoint. Provisional status in this app is resolved in this order:
explicit consumer flag, presence of a provisional rating for that format, then
`isReliable` being false, and only as a last resort the old reliability under
60 heuristic, which is always labelled as inferred in the UI.
`ExternalUserResponse` identity fields: `id` is the DUPR id string (example
`XOME32`), plus `fullName`, `firstName`, `lastName`, `gender`, `age`, `address`.
`performance` is `{singles: {win, loss, total}, doubles: {win, loss, total}}`.

Other partner endpoints in the spec, not used here: club members rating,
club match search, match create/update/batch/delete/annotate, rating change
subscriptions (`/{version}/subscribe/rating-changes`), webhook registration
and topics, provisional rating create/update/delete, user invite, events
(UAT only), and member benefits.

## Unofficial consumer API (api.dupr.gg)

Base `https://api.dupr.gg`, version `v1.0`. Undocumented and unsupported; it
can change without notice.

* Login: `POST /auth/v1.0/login/` with `{email, password}` returns
  `result.accessToken`; send it as `Authorization: Bearer <token>`.
* Player: `GET /player/v1.0/{id}` returns `result` with ratings nested under
  `result.ratings`. Known quirk: no DuprId field in the player response, and
  the current rating is always in `ratings.doubles` / `ratings.singles` even
  when a verified rating exists.
* Ratings object fields (flattened by `dupr_db.py` in duprly):
  `singles`, `doubles`, `singlesVerified`, `doublesVerified`,
  `singlesProvisional`, `doublesProvisional` (booleans, note: no `is` prefix),
  plus reliability scores in newer payloads. Display rule from duprly: when a
  rating is not provisional, show the verified value if present, otherwise
  the current value; when provisional, show the current value with a marker.
* Search: `POST /player/v1.0/search` with
  `{query, limit, offset, includeUnclaimedPlayers, filter}`. Limit is capped
  at 25 by the API. This is the endpoint the old handoff was missing.
* Match history: `GET /player/v1.0/{id}/history?limit=100&offset=N` returns
  `result.{total, offset, limit, hits}`. Hit shape (from `dupr_resources.py`):
  `{matchId, userId, displayIdentity, confirmed, eventDate, eventFormat,
  matchScoreAdded, matchSource, matchType, teams}` where each team is
  `{player1, player2, game1, game2, game3, winner}` and each player carries
  minimal fields (`id`, `duprId`, `fullName`, plus flat rating fields) with a
  different id type than the player endpoint.
* Rating history (best effort in this app): `POST /player/v1.0/{id}/rating-history`
  with `{type, limit, offset, sortBy}`, one format per call, as implemented by
  the offsetkeyz client. If it fails, the app simply shows no chart.
