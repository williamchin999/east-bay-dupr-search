#!/usr/bin/env python3
"""
Run Rally Rating Lookup with REAL DUPR data.

Run this on your own machine. It asks for your credentials in this console
window, keeps them only in this process's environment while the server runs,
and never writes them to disk, a log, or the browser.

    python3 scripts/run_live.py    # then pick 1 or 2
    scripts\run_live.bat           # Windows: double click

Pick 1 if you have an ordinary DUPR account (the email and password you use
in the DUPR app or at dashboard.dupr.com). Note: if your account only signs
in with Google or Apple and has no password, set a password in DUPR first;
the API login needs one.

Pick 2 if DUPR issued you partner API credentials (a Client Key and a
Client Secret).

Stop the server with Ctrl+C.
"""
import getpass
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent


def ask(prompt, secret=False):
    if secret:
        return getpass.getpass(prompt).strip()
    return input(prompt).strip()


def main():
    env = dict(os.environ)
    have_consumer = env.get("DUPR_EMAIL") and env.get("DUPR_PASSWORD")
    have_partner = env.get("DUPR_CLIENT_KEY") and env.get("DUPR_CLIENT_SECRET")

    if not (have_consumer or have_partner or env.get("DUPR_TOKEN")):
        print("Rally Rating Lookup, live mode")
        print("  1  My DUPR account login (email and password)")
        print("  2  Partner API credentials (Client Key and Client Secret)")
        choice = ask("Choose 1 or 2: ")
        if choice == "1":
            env["DUPR_EMAIL"] = ask("DUPR email: ")
            env["DUPR_PASSWORD"] = ask("DUPR password (typing stays hidden): ", secret=True)
            if not env["DUPR_EMAIL"] or not env["DUPR_PASSWORD"]:
                print("Email and password are both required.")
                return 1
        elif choice == "2":
            env["DUPR_CLIENT_KEY"] = ask("Client Key: ")
            env["DUPR_CLIENT_SECRET"] = ask("Client Secret (typing stays hidden): ", secret=True)
            if not env["DUPR_CLIENT_KEY"] or not env["DUPR_CLIENT_SECRET"]:
                print("Client Key and Client Secret are both required.")
                return 1
            env.pop("DUPR_EMAIL", None)
            env.pop("DUPR_PASSWORD", None)
        else:
            print("Nothing started. Run again and choose 1 or 2.")
            return 1

    port = env.get("PORT", "8000")
    print(f"Starting the live server at http://localhost:{port}")
    print("Leave this window open while you use the site. Ctrl+C stops it.")
    try:
        return subprocess.call([sys.executable, str(HERE.parent / "src" / "server.py")], env=env)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
