import os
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


LOCAL_FILE = Path(__file__).parent.parent / "data" / "pickleheads_players.json"
