import json
import urllib.error
import urllib.parse
from http.server import BaseHTTPRequestHandler
from config import *
from dupr import *
from local import *
from normalise import *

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
                    "localGroups": local_groups(),
                    "build": BUILD,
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
                local = [local_payload(a)
                         for a in rank_local(q, limit=max(limit, 500))]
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
            if parts[:2] == ["api", "browse"] and len(parts) == 2:
                def _num(key):
                    raw = (qs.get(key) or [None])[0]
                    try:
                        return float(raw) if raw not in (None, "") else None
                    except ValueError:
                        return None
                hits, total = browse_players(
                    group=(qs.get("group") or [""])[0] or None,
                    min_rating=_num("min"), max_rating=_num("max"),
                    rated=(qs.get("rated") or ["all"])[0],
                    section=(qs.get("section") or [""])[0] or None,
                    sort=(qs.get("sort") or ["rating_desc"])[0],
                    limit=int((qs.get("limit") or [50])[0]),
                    offset=int((qs.get("offset") or [0])[0]))
                return self._json(200, {"hits": hits, "total": total,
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
