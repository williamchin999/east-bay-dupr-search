from datetime import datetime, timezone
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
