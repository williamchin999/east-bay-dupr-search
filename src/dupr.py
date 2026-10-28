import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from config import *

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


