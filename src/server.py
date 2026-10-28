#!/usr/bin/env python3
"""Rally Rating Lookup entrypoint (split into modules for readability)."""
import os
from http.server import ThreadingHTTPServer

from config import *
from dupr import *
from local import *
from normalise import *
from handlers import *

PORT = int(os.environ.get("PORT", "8000")) if "PORT" not in globals() else PORT
HOST = os.environ.get("HOST", HOST)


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
