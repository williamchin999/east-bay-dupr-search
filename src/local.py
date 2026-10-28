import json
from config import *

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
        raw = json.loads(LOCAL_FILE.read_text(encoding="utf-8"))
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
            "source": "pickleheads",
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

