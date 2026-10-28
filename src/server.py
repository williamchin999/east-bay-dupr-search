#!/usr/bin/env python3
"""
Rally Rating Lookup: a small proxy plus static file server (Python stdlib only).

Why a server at all? The DUPR APIs do not allow browser calls (CORS) and they
need credentials, which must never be shipped to the browser.

Three modes, picked automatically from the environment:

1. Partner mode (official API, recommended if you have partner access)
       DUPR_CLIENT_KEY=... DUPR_CLIENT_SECRET=... python3 src/server.py
   Base URL defaults to https://prod.mydupr.com/api
   Set DUPR_ENV=uat (or DUPR_PARTNER_BASE=https://uat.mydupr.com/api) for UAT.
   Auth: POST /auth/v1.0/token with header
         x-authorization: base64(ClientKey:ClientSecret)
   The returned Bearer token is valid about 1 hour and is cached in memory.

2. Consumer mode (unofficial api.dupr.gg API, uses a personal DUPR login)
       DUPR_EMAIL=you@x.com DUPR_PASSWORD=... python3 src/server.py
       DUPR_TOKEN=<bearer token> python3 src/server.py
   Base URL defaults to https://api.dupr.gg (override with DUPR_BASE_URL).

3. Local mode (no credentials set): the bundled Pickleheads group
   snapshot is the data source. Search, suggestions, the random player
   list and player profiles all come from that static data; there is no
   fictional sample data in this mode.

Hosting: set HOST=0.0.0.0 and let the platform assign PORT. See deploy/DEPLOY.md.

Endpoints this server exposes to the browser:
    GET /api/mode
    GET /api/search?q=<name or id>&limit=25&offset=0
    GET /api/suggest?q=<partial name>&limit=8   instant suggestions from the
        bundled Pickleheads group snapshot
    GET /api/random?count=50                    random players from that snapshot
    GET /api/local/player?name=<exact name>     one player from that snapshot
    GET /api/player/<duprId>
    GET /api/player/<duprId>/history?limit=100
    GET /api/player/<duprId>/rating_history?limit=100

The full official OpenAPI document this was built against ships in the
docs folder as docs/dupr_partner_openapi.json (fetched live from
https://prod.mydupr.com/api/v3/api-docs/DUPR%20Partner%20APIs).
See docs/API_ENDPOINTS.md for the endpoint map and the exact response fields used.
"""
import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VER = os.environ.get("DUPR_VERSION", "v1.0")
PORT = int(os.environ.get("PORT", "8000"))
# Local runs stay on 127.0.0.1. Hosting platforms must set HOST=0.0.0.0 (the
# deploy files in this project already do) or the platform cannot route
# traffic to the process and the deploy fails with "no open ports detected".
HOST = os.environ.get("HOST", "127.0.0.1")
STATIC = Path(__file__).parent / "static"

# --------------------------------------------------------------------------
# Mode selection
# --------------------------------------------------------------------------
CLIENT_KEY = os.environ.get("DUPR_CLIENT_KEY")
CLIENT_SECRET = os.environ.get("DUPR_CLIENT_SECRET")
PARTNER = bool(CLIENT_KEY and CLIENT_SECRET)
if os.environ.get("DUPR_PARTNER_BASE"):
    PARTNER_BASE = os.environ["DUPR_PARTNER_BASE"].rstrip("/")
elif os.environ.get("DUPR_ENV", "").lower() == "uat":
    PARTNER_BASE = "https://uat.mydupr.com/api"
else:
    PARTNER_BASE = "https://prod.mydupr.com/api"

CONSUMER_BASE = os.environ.get("DUPR_BASE_URL", "https://api.dupr.gg").rstrip("/")
_token = os.environ.get("DUPR_TOKEN")
_token_expiry = 0.0
CONSUMER = bool(_token or (os.environ.get("DUPR_EMAIL") and os.environ.get("DUPR_PASSWORD")))
LIVE = PARTNER or CONSUMER
MODE = "partner" if PARTNER else ("consumer" if CONSUMER else "local")


class DuprError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


FRIENDLY = {
    400: "DUPR rejected the request (400). Check the player id or search text.",
    401: "DUPR login failed or the token expired (401). Check the credentials in the server environment.",
    403: "DUPR refused access (403). This account or partner key may not have permission for that player or endpoint.",
    404: "Player not found (404). Check the DUPR id.",
    409: "Conflict with DUPR (409).",
    417: "DUPR account expired (417). Contact DUPR support.",
    429: "Rate limited by DUPR (429). Wait a bit and try again.",
    500: "DUPR returned an internal error (500).",
    503: "DUPR is temporarily unavailable (503). Try again shortly.",
}


def _request(base, method, path, body=None, headers=None, auth=True, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    if auth and token:
        req.add_header("Authorization", f"Bearer {token}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        msg = None
        try:
            payload = json.loads(e.read().decode() or "{}")
            msg = payload.get("message") or payload.get("error")
        except Exception:
            pass
        raise DuprError(e.code, msg or FRIENDLY.get(e.code, f"DUPR API returned {e.code}"))
    except urllib.error.URLError as e:
        raise DuprError(502, f"Could not reach the DUPR API: {e.reason}")


def unwrap(payload):
    """Both DUPR APIs wrap results as {status, message, result}."""
    if isinstance(payload, dict) and "result" in payload:
        return payload["result"]
    return payload


# --------------------------------------------------------------------------
# Consumer mode (unofficial api.dupr.gg)
# --------------------------------------------------------------------------
def consumer_login():
    global _token, _token_expiry
    out = _request(
        CONSUMER_BASE, "POST", "/auth/v1.0/login/",
        {"email": os.environ["DUPR_EMAIL"], "password": os.environ["DUPR_PASSWORD"]},
        auth=False,
    )
    _token = out["result"]["accessToken"]
    _token_expiry = time.time() + 50 * 60
    return _token


def consumer_call(method, path, body=None):
    if not _token and os.environ.get("DUPR_EMAIL"):
        consumer_login()
    try:
        return _request(CONSUMER_BASE, method, path, body, token=_token)
    except DuprError as e:
        if e.status in (401, 403) and os.environ.get("DUPR_EMAIL"):
            consumer_login()
            return _request(CONSUMER_BASE, method, path, body, token=_token)
        raise


# --------------------------------------------------------------------------
# Partner mode (official API)
# --------------------------------------------------------------------------
def partner_token(force=False):
    global _token, _token_expiry
    if PARTNER and not force and _token and time.time() < _token_expiry:
        return _token
    cred = base64.b64encode(f"{CLIENT_KEY}:{CLIENT_SECRET}".encode()).decode()
    out = _request(
        PARTNER_BASE, "POST", f"/auth/{VER}/token",
        headers={"x-authorization": cred}, auth=False,
    )
    result = unwrap(out)
    tok = result.get("token") if isinstance(result, dict) else None
    if not tok:
        raise DuprError(401, "Partner token call succeeded but returned no token.")
    _token = tok
    _token_expiry = time.time() + 50 * 60  # tokens are valid 1 hour; refresh early
    exp = result.get("expiry") if isinstance(result, dict) else None
    if exp:
        try:
            dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            _token_expiry = min(_token_expiry, dt.timestamp() - 60)
        except Exception:
            pass
    return _token


def partner_call(method, path, body=None):
    try:
        return _request(PARTNER_BASE, method, path, body, token=partner_token())
    except DuprError as e:
        if e.status in (401, 403):
            return _request(PARTNER_BASE, method, path, body, token=partner_token(force=True))
        raise


def live_call(method, path, body=None):
    return partner_call(method, path, body) if PARTNER else consumer_call(method, path, body)


# --------------------------------------------------------------------------
# Live operations (one implementation per API flavour)
# --------------------------------------------------------------------------
def live_player(pid):
    if PARTNER:
        # Extended detail first (ratings + performance + metrics), then the
        # plain user call, then batch, whichever the partner key is allowed.
        last = None
        for attempt in (
            lambda: unwrap(partner_call("GET", f"/user/{VER}/{urllib.parse.quote(pid)}/details")),
            lambda: unwrap(partner_call("GET", f"/user/{VER}/{urllib.parse.quote(pid)}")),
            lambda: (unwrap(partner_call("POST", f"/user/{VER}/batch", {"duprIds": [pid]})) or {}),
        ):
            try:
                out = attempt()
                if isinstance(out, dict) and out.get("users"):
                    out = out["users"][0]
                if isinstance(out, dict) and (out.get("fullName") or out.get("ratings")):
                    _merge_provisional(out, pid)
                    return out
            except DuprError as e:
                last = e
                if e.status not in (403, 404):
                    raise
        raise last or DuprError(404, "Player not found (404). Check the DUPR id.")
    return unwrap(consumer_call("GET", f"/player/{VER}/{urllib.parse.quote(pid)}"))


def _merge_provisional(raw, pid):
    """Partner only: fill ratings.provisionalRatings from its own endpoint."""
    ratings = raw.get("ratings") or {}
    if ratings.get("provisionalRatings"):
        return
    try:
        prov = unwrap(partner_call("POST", f"/user/{VER}/provisional_rating", {"duprId": pid}))
        if isinstance(prov, dict) and (prov.get("singlesRating") is not None or prov.get("doublesRating") is not None):
            ratings["provisionalRatings"] = prov
            raw["ratings"] = ratings
    except DuprError:
        pass  # provisional endpoint is optional for display; never fail the lookup


def live_search(q, limit=25, offset=0):
    limit = max(1, min(int(limit), 100 if PARTNER else 25))
    offset = max(0, int(offset))
    if PARTNER:
        out = unwrap(partner_call("POST", f"/user/{VER}/search",
                                  {"query": q, "offset": offset, "limit": limit}))
        hits = (out or {}).get("hits", []) if isinstance(out, dict) else []
        return {"hits": hits, "total": (out or {}).get("total", len(hits)),
                "offset": offset, "limit": limit}
    out = unwrap(consumer_call("POST", f"/player/{VER}/search", {
        "query": q, "limit": limit, "offset": offset,
        "includeUnclaimedPlayers": True, "filter": {},
    }))
    if isinstance(out, dict):
        hits = out.get("hits", out.get("results", []))
        return {"hits": hits, "total": out.get("total", len(hits)),
                "offset": out.get("offset", offset), "limit": out.get("limit", limit)}
    return {"hits": out or [], "total": len(out or []), "offset": offset, "limit": limit}


def live_history(pid, max_matches=100):
    if PARTNER:
        # Required body: duprId, startDate and endDate as epoch seconds,
        # eventFormat list, offset, limit. Response schema says {results:[...]}
        # while the docs example shows {hits,totalHits,...}; accept both.
        body = {
            "duprId": pid,
            "startDate": 946684800,  # 2000-01-01, wide enough for any real match
            "endDate": int(time.time()) + 86400,
            "eventFormat": ["SINGLES", "DOUBLES"],
            "offset": 0, "limit": max(1, min(int(max_matches), 100)),
        }
        out = unwrap(partner_call("POST", "/match/history/search", body))
        if isinstance(out, dict):
            return out.get("results", out.get("hits", []))
        return out or []
    hits, offset = [], 0
    while True:
        res = unwrap(consumer_call(
            "GET", f"/player/{VER}/{urllib.parse.quote(pid)}/history?limit=25&offset={offset}"))
        page = res.get("hits", []) if isinstance(res, dict) else []
        hits.extend(page)
        total = res.get("total", 0) if isinstance(res, dict) else 0
        offset += (res.get("limit", 25) or 25) if isinstance(res, dict) else 25
        if offset >= total or len(hits) >= max_matches or not page:
            return hits[:max_matches]


def live_rating_history(pid, limit=100):
    if PARTNER:
        q = urllib.parse.urlencode({"duprId": pid, "offset": 0, "limit": int(limit)})
        out = unwrap(partner_call("POST", f"/history?{q}"))
        if isinstance(out, dict):
            return out.get("results", out.get("hits", []))
        return out or []
    # Consumer API: one call per format; this endpoint is best effort only.
    entries = []
    for fmt in ("DOUBLES", "SINGLES"):
        try:
            out = unwrap(consumer_call("POST", f"/player/{VER}/{urllib.parse.quote(pid)}/rating-history",
                                       {"type": fmt, "limit": int(limit), "offset": 0, "sortBy": "desc"}))
            rows = out.get("hits", out.get("results", [])) if isinstance(out, dict) else (out or [])
            entries.extend(rows)
        except DuprError:
            pass
    return entries


# --------------------------------------------------------------------------
# Local Pickleheads snapshot and instant suggestion search.
#
# data/pickleheads_players.json is a static scrape (2026-10-27) of the two
# Pickleheads groups on William's account: 1,509 member entries with the
# single rating Pickleheads displays per member card. It powers a fast,
# offline, Google style suggestion search. It never updates itself and it
# is not DUPR API data; ratings are labelled with their source in the UI.
# --------------------------------------------------------------------------
LOCAL_FILE = Path(__file__).parent.parent / "data" / "pickleheads_players.json"


def build_local_index(entries):
    """Aggregate raw entries by player name (exact spelling as displayed)."""
    index = {}
    for e in entries:
        name = e["n"]
        agg = index.setdefault(name, {"name": name, "entries": [], "groups": [],
                                      "bestRating": None, "bestDisplay": None})
        agg["entries"].append({"group": e["g"], "rating": e["r"],
                                "display": e["d"], "section": e["s"]})
        if e["g"] not in agg["groups"]:
            agg["groups"].append(e["g"])
        if e["r"] is not None and (agg["bestRating"] is None or e["r"] > agg["bestRating"]):
            agg["bestRating"] = e["r"]
            agg["bestDisplay"] = e["d"]
    return index


def _load_local_index():
    """Returns (index, scraped_on, error). The app still runs without the
    snapshot file, but the error is kept and reported, never silent: an
    empty index makes search and the random list look broken."""
    try:
        raw = json.loads(LOCAL_FILE.read_text())
        return build_local_index(raw["entries"]), raw.get("scraped_on"), None
    except Exception as e:  # noqa: BLE001
        return {}, None, f"{type(e).__name__}: {e}"


LOCAL_INDEX, LOCAL_SCRAPED_ON, LOCAL_LOAD_ERROR = _load_local_index()


# Common first name nicknames, both directions: searching a nickname
# finds the full name and the other way round (Bill finds William,
# Mike finds Michael, Liz finds Elizabeth). Part of the lazy matching
# in _score_name, alongside the fuzzy typo tier.
_NICKNAME_PAIRS = [
    ("william", "bill"), ("william", "will"), ("william", "liam"),
    ("william", "willie"), ("robert", "bob"), ("robert", "rob"),
    ("richard", "rick"), ("richard", "dick"), ("richard", "rich"),
    ("michael", "mike"), ("michael", "mick"), ("james", "jim"),
    ("james", "jimmy"), ("james", "jamie"), ("joseph", "joe"),
    ("joseph", "joey"), ("thomas", "tom"), ("thomas", "tommy"),
    ("daniel", "dan"), ("daniel", "danny"), ("david", "dave"),
    ("steven", "steve"), ("stephen", "steve"), ("christopher", "chris"),
    ("christian", "chris"), ("nicholas", "nick"), ("anthony", "tony"),
    ("andrew", "andy"), ("andrew", "drew"), ("matthew", "matt"),
    ("benjamin", "ben"), ("samuel", "sam"), ("samantha", "sam"),
    ("alexander", "alex"), ("alexandra", "alex"), ("joshua", "josh"),
    ("zachary", "zach"), ("zachary", "zack"), ("gregory", "greg"),
    ("jeffrey", "jeff"), ("jonathan", "jon"), ("jonathan", "jonathan"),
    ("timothy", "tim"), ("edward", "ed"), ("edward", "ted"),
    ("theodore", "ted"), ("theodore", "theo"), ("albert", "al"),
    ("alan", "al"), ("raymond", "ray"), ("lawrence", "larry"),
    ("gerald", "jerry"), ("ronald", "ron"), ("donald", "don"),
    ("kenneth", "ken"), ("kenneth", "kenny"), ("frederick", "fred"),
    ("patrick", "pat"), ("patricia", "pat"), ("patricia", "tricia"),
    ("katherine", "kate"), ("katherine", "katie"), ("katherine", "kathy"),
    ("elizabeth", "liz"), ("elizabeth", "beth"), ("elizabeth", "betty"),
    ("margaret", "maggie"), ("margaret", "peggy"), ("margaret", "meg"),
    ("susan", "sue"), ("susan", "susie"), ("jennifer", "jenny"),
    ("jennifer", "jen"), ("jessica", "jess"), ("jessica", "jessie"),
    ("rebecca", "becky"), ("victoria", "vicky"), ("victoria", "tori"),
    ("danielle", "dani"), ("deborah", "deb"), ("kimberly", "kim"),
    ("barbara", "barb"), ("barbara", "barbie"), ("cynthia", "cindy"),
    ("charles", "chuck"), ("charles", "charlie"), ("charles", "chas"),
    ("henry", "hank"), ("john", "jack"), ("john", "johnny"),
    ("harry", "henry"), ("walter", "walt"), ("walter", "wally"),
    ("arthur", "art"), ("albert", "bert"), ("herbert", "herb"),
    ("francis", "frank"), ("franklin", "frank"), ("eugene", "gene"),
    ("vincent", "vince"), ("vincent", "vinny"), ("leonard", "leo"),
    ("leonard", "len"), ("bernard", "bernie"), ("raymond", "ray"),
    ("stanley", "stan"), ("russell", "russ"), ("randall", "randy"),
    ("douglas", "doug"), ("dennis", "denny"), ("terrence", "terry"),
    ("lawrence", "larry"), ("gerald", "gerry"), ("jerome", "jerry"),
    ("frederick", "freddie"), ("alfred", "fred"), ("alfred", "al"),
    ("josiah", "josh"), ("jacob", "jake"), ("nathan", "nate"),
    ("nathaniel", "nate"), ("nathaniel", "nathan"), ("jonathan", "nathan"),
    ("gabriel", "gabe"), ("zachary", "zach"), ("isaac", "ike"),
    ("samuel", "sammy"), ("cameron", "cam"), ("mitchell", "mitch"),
    ("brandon", "brand"), ("justin", "just"), ("austin", "aust"),
    ("victor", "vic"), ("marcus", "marc"), ("lucas", "luke"),
    ("calvin", "cal"), ("clifford", "cliff"), ("chester", "chet"),
    ("curtis", "curt"), ("dustin", "dusty"), ("phillip", "phil"),
    ("philip", "phil"), ("stephen", "steve"), ("tobias", "toby"),
    ("oliver", "ollie"), ("oscar", "ozzy"), ("frederick", "fred"),
]
ALIASES = {}
for _a, _b in _NICKNAME_PAIRS:
    if _a != _b:
        ALIASES.setdefault(_a, set()).add(_b)
        ALIASES.setdefault(_b, set()).add(_a)


def _score_name(ql, qtokens, name):
    """Rank one name against a query. Higher is a better match, 0 is no match."""
    nl = name.lower()
    if nl == ql:
        return 100
    ntokens = [t.strip(".") for t in nl.replace("(", " ").replace(")", " ").split()]
    if nl.startswith(ql):
        return 85
    if qtokens and all(any(t.startswith(qt) for t in ntokens) for qt in qtokens):
        return 80
    if ql in nl:
        return 55
    if qtokens and all(qt in nl for qt in qtokens):
        return 45
    if qtokens and ntokens:
        def _token_ok(qt):
            return any(t.startswith(qt) or qt in t or t in ALIASES.get(qt, ())
                       or qt in ALIASES.get(t, ()) for t in ntokens)
        if all(_token_ok(qt) for qt in qtokens) and any(
                any(t in ALIASES.get(qt, ()) or qt in ALIASES.get(t, ())
                    for t in ntokens) for qt in qtokens):
            return 40
    squished_q = ql.replace(" ", "")
    squished_n = nl.replace(" ", "").replace(".", "")
    it = iter(squished_n)
    if squished_q and all(ch in it for ch in squished_q):
        return 25
    if qtokens and ntokens:
        import difflib
        if all(max(difflib.SequenceMatcher(None, qt, t).ratio() for t in ntokens) >= 0.8
               for qt in qtokens):
            return 18
    return 0


def rank_local(query, index=None, limit=8):
    """Best matching aggregated players from the local snapshot."""
    index = LOCAL_INDEX if index is None else index
    ql = (query or "").strip().lower()
    if not ql:
        return []
    qtokens = [t.strip(".") for t in ql.split() if t.strip(".")]
    scored = []
    for agg in index.values():
        s = _score_name(ql, qtokens, agg["name"])
        if s:
            scored.append((s, agg))
    scored.sort(key=lambda x: (-x[0],
                               -(x[1]["bestRating"] if x[1]["bestRating"] is not None else -1),
                               x[1]["name"].lower()))
    return [agg for _, agg in scored[:int(limit)]]


def local_payload(agg):
    return {"name": agg["name"], "rating": agg["bestRating"],
            "display": agg["bestDisplay"], "groups": agg["groups"],
            "entries": agg["entries"], "source": "pickleheads",
            "scrapedOn": LOCAL_SCRAPED_ON}


def suggest(query, limit=8):
    """Suggestion list for the search box, from the Pickleheads snapshot."""
    return [local_payload(a) for a in rank_local(query, limit=limit)]


def random_local(count=50, index=None):
    """A random sample of distinct players from the Pickleheads snapshot."""
    import random as _random
    index = LOCAL_INDEX if index is None else index
    players = list(index.values())
    count = max(1, min(int(count), len(players))) if players else 0
    return [local_payload(a) for a in _random.sample(players, count)]


# --------------------------------------------------------------------------
# Normalisation: every API flavour becomes one UI shape.
#
# Consumer ratings object (nested under "ratings", or flat on search hits):
#   doubles, singles                    current rating, string, "NR" if unrated
#   doublesVerified, singlesVerified    verified rating, shown when not provisional
#   doublesProvisional, singlesProvisional   explicit provisional flags
#   doublesReliabilityScore, singlesReliabilityScore   0 to 100 in the app
#
# Partner ratings object (ExternalUserRatingResponse):
#   doubles, singles                    strings
#   isDoublesReliable, isSinglesReliable
#   doublesReliabilityScore, singlesReliabilityScore
#   provisionalRatings {doublesRating, singlesRating, coach}
#   doublesHalfLife, singlesHalfLife
# There is no PlayerRatingResponse schema in the partner spec; the search,
# detail and batch responses above are what actually exists.
# --------------------------------------------------------------------------
RATING_KEYS = (
    "doubles", "singles", "doublesVerified", "singlesVerified",
    "doublesProvisional", "singlesProvisional",
    "isDoublesProvisional", "isSinglesProvisional",
    "doublesReliabilityScore", "singlesReliabilityScore",
    "isDoublesReliable", "isSinglesReliable",
    "provisionalRatings", "doublesHalfLife", "singlesHalfLife",
)


def pick(d, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def _as_rating(value):
    """Ratings always display with three decimals, the way DUPR shows them."""
    if value in (None, "", "NR", 0, "0", "0.0"):
        return None
    try:
        return f"{float(value):.3f}"
    except (TypeError, ValueError):
        return str(value)


def _reliability(value):
    """Normalise a reliability score to 0 to 100, or None if not reported."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if 0 < v <= 1:
        v = v * 100  # some sources report a fraction
    return round(max(0.0, min(100.0, v)), 1)


def _format_block(r, fmt):
    """fmt is 'doubles' or 'singles'. r is the ratings object."""
    cap = fmt.capitalize()
    current = _as_rating(pick(r, fmt, f"{fmt}Rating"))
    verified = _as_rating(pick(r, f"{fmt}Verified"))
    prov_obj = r.get("provisionalRatings") or {}
    prov_rating = _as_rating(prov_obj.get(f"{fmt}Rating"))
    reliable = pick(r, f"is{cap}Reliable")
    reliability = _reliability(r.get(f"{fmt}ReliabilityScore"))
    explicit = pick(r, f"{fmt}Provisional", f"is{cap}Provisional")

    provisional, source = None, None
    if explicit is not None:
        provisional, source = bool(explicit), "flag"
    elif prov_rating is not None:
        provisional, source = True, "provisionalRatings"
    elif reliable is not None:
        provisional, source = (not bool(reliable)), "reliableFlag"

    # Display rule from duprly: a non provisional rating shows its verified
    # value when one exists; a provisional rating shows the current value.
    rating = current
    if provisional is False and verified is not None:
        rating = verified
    if rating is None and prov_rating is not None:
        rating = prov_rating

    inferred = False
    if provisional is None and reliability is not None:
        # Last resort heuristic only, and always labelled as inferred in the UI.
        # It is not a DUPR rule; it exists so older consumer payloads that carry
        # a score but no flag still show something sensible.
        provisional, source, inferred = reliability < 60, "inferred", True

    return {
        "rating": rating or "NR",
        "currentRating": current,
        "verifiedRating": verified,
        "provisionalRating": prov_rating,
        "reliability": reliability,
        "reliable": reliable,
        "halfLife": r.get(f"{fmt}HalfLife"),
        "provisional": bool(provisional) if provisional is not None else None,
        "provisionalSource": source,
        "provisionalInferred": inferred,
    }


def normalise_player(raw):
    raw = raw or {}
    r = raw.get("ratings")
    if not isinstance(r, dict):
        r = {k: raw[k] for k in RATING_KEYS if k in raw}
    perf = raw.get("performance") or {}
    stats = ((raw.get("metrics") or {}).get("statistics") or {})
    return {
        "id": pick(raw, "id", "duprId", "playerId"),
        "name": pick(raw, "fullName", "name") or " ".join(
            x for x in [raw.get("firstName"), raw.get("lastName")] if x) or "Unknown",
        "location": pick(raw, "shortAddress", "address", "location"),
        "age": raw.get("age"),
        "gender": raw.get("gender"),
        "imageUrl": raw.get("imageUrl"),
        "doubles": _format_block(r, "doubles"),
        "singles": _format_block(r, "singles"),
        "performance": {
            "doubles": perf.get("doubles"),
            "singles": perf.get("singles"),
        },
        "careerHigh": {
            "doubles": _as_rating(pick(stats.get("doubles") or {}, "careerHigh")),
            "singles": _as_rating(pick(stats.get("singles") or {}, "careerHigh")),
        },
        "raw": raw,
    }


def _player_name(p):
    if isinstance(p, str):
        return p
    if isinstance(p, dict):
        return p.get("fullName") or p.get("name") or " ".join(
            x for x in [p.get("firstName"), p.get("lastName")] if x)
    return None


def _epoch_to_date(v):
    if v in (None, ""):
        return None
    if isinstance(v, str):
        return v[:10]
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n > 1e12:  # milliseconds
        n = n / 1000
    return datetime.fromtimestamp(n, tz=timezone.utc).strftime("%Y-%m-%d")


def normalise_match(m, target_id=None):
    """One match shape for the UI, from any of the real source shapes."""
    m = m or {}
    # Partner match search entry: ratings nested under "rating", no teams.
    rating = m.get("rating") or {}
    fmt = (m.get("matchFormat") or m.get("eventFormat") or m.get("format") or "").upper()
    teams = []
    for t in m.get("teams", []) or []:
        if not isinstance(t, dict):
            continue
        names, games = [], []
        if "players" in t:  # legacy shape
            names = [n for n in (_player_name(p) for p in t.get("players", [])) if n]
            games = [t[k] for k in ("game1", "game2", "game3") if t.get(k) is not None]
            if not games and t.get("score") is not None:
                games = [t["score"]]
        else:  # consumer shape: player1 / player2 plus game1..game3
            for key in ("player1", "player2"):
                n = _player_name(t.get(key))
                if n:
                    names.append(n)
            games = [t[k] for k in ("game1", "game2", "game3") if t.get(k) is not None]
        teams.append({
            "names": names,
            "games": games,
            "score": games[0] if games else None,
            "winner": t.get("winner"),
            "delta": t.get("delta"),
        })
    if teams and all(t["winner"] is None for t in teams):
        scores = [sum(g for g in t["games"] if isinstance(g, (int, float))) for t in teams]
        if scores and len(set(scores)) > 1:
            best = max(scores)
            for t, s in zip(teams, scores):
                t["winner"] = s == best
    change = None
    if fmt.startswith("DOUBLE"):
        change = rating.get("doublesRatingChange")
    elif fmt.startswith("SINGLE"):
        change = rating.get("singlesRatingChange")
    return {
        "matchId": m.get("matchId") or m.get("id"),
        "date": _epoch_to_date(m.get("matchDate") or m.get("eventDate") or m.get("date")),
        "format": fmt,
        "eventName": m.get("eventName") or m.get("displayString") or m.get("displayIdentity") or "",
        "confirmed": m.get("confirmed"),
        "source": m.get("matchSource"),
        "teams": teams,
        "ratingChange": change,
        "preRating": rating.get("preDoublesRating") if fmt.startswith("DOUBLE") else rating.get("preSinglesRating"),
        "postRating": rating.get("postDoublesRating") if fmt.startswith("DOUBLE") else rating.get("postSinglesRating"),
        "raw": m,
    }


def normalise_rating_history(rows):
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        out.append({
            "matchId": row.get("matchId"),
            "date": _epoch_to_date(row.get("date") or row.get("matchDate")
                                   or row.get("created") or row.get("modified")),
            "doubles": row.get("doubles") if row.get("doubles") not in (0, "0") else row.get("postDoublesRating"),
            "singles": row.get("singles") if row.get("singles") not in (0, "0") else row.get("postSinglesRating"),
            "adminAdjusted": row.get("adminAdjusted"),
            "raw": row,
        })
    out.sort(key=lambda x: x["date"] or "")
    return out


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
class H(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _fail(self, e):
        if isinstance(e, DuprError):
            return self._json(e.status if 400 <= e.status < 600 else 502,
                              {"error": e.message, "status": e.status})
        if isinstance(e, urllib.error.HTTPError):
            return self._json(e.code, {"error": FRIENDLY.get(e.code, f"DUPR API returned {e.code}")})
        return self._json(500, {"error": str(e)})

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        parts = [p for p in u.path.split("/") if p]
        try:
            if u.path == "/health":
                return self._json(200, {"status": "ok", "mode": MODE})
            if u.path == "/api/mode":
                return self._json(200, {
                    "mode": MODE,
                    "live": LIVE,
                    "base": PARTNER_BASE if PARTNER else (CONSUMER_BASE if CONSUMER else None),
                    "search": True,
                    "ratingHistory": True,
                    "localPlayers": len(LOCAL_INDEX),
                    "localScrapedOn": LOCAL_SCRAPED_ON,
                    "localFile": str(LOCAL_FILE),
                    "localError": LOCAL_LOAD_ERROR,
                })
            if parts[:2] == ["api", "search"] and len(parts) == 2:
                q = (qs.get("q") or [""])[0].strip()
                limit = int((qs.get("limit") or [25])[0])
                offset = int((qs.get("offset") or [0])[0])
                if not q:
                    return self._json(400, {"error": "Enter a name or a DUPR id."})
                if LIVE:
                    res = live_search(q, limit, offset)
                    hits = [normalise_player(h) for h in res["hits"]]
                    for h in hits:
                        h.pop("raw", None)
                    total, off, lim = res["total"], res["offset"], res["limit"]
                else:
                    hits, total, off, lim = [], 0, offset, limit
                local = [local_payload(a) for a in rank_local(q, limit=limit)]
                return self._json(200, {"hits": hits, "total": total,
                                        "offset": off, "limit": lim,
                                        "local": local})
            if parts[:2] == ["api", "suggest"] and len(parts) == 2:
                q = (qs.get("q") or [""])[0].strip()
                limit = int((qs.get("limit") or [8])[0])
                if not q:
                    return self._json(200, {"hits": []})
                return self._json(200, {"hits": suggest(q, limit)})
            if parts[:2] == ["api", "random"] and len(parts) == 2:
                count = int((qs.get("count") or [50])[0])
                return self._json(200, {"hits": random_local(count),
                                        "total": len(LOCAL_INDEX),
                                        "scrapedOn": LOCAL_SCRAPED_ON})
            if parts[:3] == ["api", "local", "player"] and len(parts) == 3:
                name = (qs.get("name") or [""])[0].strip()
                agg = LOCAL_INDEX.get(name)
                if agg is None:
                    low = name.lower()
                    agg = next((a for a in LOCAL_INDEX.values()
                                if a["name"].lower() == low), None)
                if agg is None:
                    return self._json(404, {"error": "That name is not in the Pickleheads snapshot."})
                return self._json(200, local_payload(agg))
            if len(parts) == 3 and parts[:2] == ["api", "player"]:
                pid = urllib.parse.unquote(parts[2])
                if LIVE:
                    return self._json(200, normalise_player(live_player(pid)))
                return self._json(404, {"error": "No DUPR credentials are set, so this server runs on the Pickleheads snapshot, which has no DUPR ids. Search a player name instead."})
            if len(parts) == 4 and parts[:2] == ["api", "player"] and parts[3] == "history":
                pid = urllib.parse.unquote(parts[2])
                limit = int((qs.get("limit") or [100])[0])
                if LIVE:
                    rows = live_history(pid, limit)
                else:
                    return self._json(404, {"error": "Match history needs live DUPR credentials; the Pickleheads snapshot has none."})
                return self._json(200, {"hits": [normalise_match(m, pid) for m in rows]})
            if len(parts) == 4 and parts[:2] == ["api", "player"] and parts[3] == "rating_history":
                pid = urllib.parse.unquote(parts[2])
                limit = int((qs.get("limit") or [100])[0])
                if LIVE:
                    rows = live_rating_history(pid, limit)
                else:
                    return self._json(404, {"error": "Rating history needs live DUPR credentials; the Pickleheads snapshot has none."})
                return self._json(200, {"entries": normalise_rating_history(rows)})
            return self._static(u.path)
        except (DuprError, urllib.error.HTTPError, Exception) as e:  # noqa: BLE001
            return self._fail(e)

    def _static(self, path):
        f = STATIC / ("index.html" if path in ("/", "") else path.lstrip("/"))
        if not f.resolve().is_relative_to(STATIC.resolve()) or not f.is_file():
            self.send_response(404)
            self.end_headers()
            return
        b = f.read_bytes()
        types = {".html": "text/html; charset=utf-8", ".css": "text/css",
                 ".js": "text/javascript", ".json": "application/json",
                 ".svg": "image/svg+xml", ".png": "image/png"}
        self.send_response(200)
        self.send_header("Content-Type", types.get(f.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    label = {"partner": f"PARTNER LIVE -> {PARTNER_BASE}",
             "consumer": f"CONSUMER LIVE -> {CONSUMER_BASE}",
             "local": "LOCAL (Pickleheads snapshot)"}[MODE]
    print(f"Mode: {label}  http://localhost:{PORT}  (listening on {HOST}:{PORT})", flush=True)
    if LOCAL_LOAD_ERROR:
        print(f"WARNING: the Pickleheads snapshot did not load from {LOCAL_FILE}", flush=True)
        print(f"  {LOCAL_LOAD_ERROR}", flush=True)
        print("  Search and the random player list will be empty until that file is in place.", flush=True)
    else:
        print(f"Pickleheads snapshot: {len(LOCAL_INDEX):,} players loaded from {LOCAL_FILE}", flush=True)
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
