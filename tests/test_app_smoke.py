"""Smoke tests against the real running app (HTTP, in process).

These exist to prove the app actually loads its people: if the
Pickleheads snapshot file is missing, unreadable or pointed at the
wrong path, the index loads empty and the page looks broken (no
suggestions, no random players) while the server still starts. The
loader now reports that failure, and these tests fail loudly on it.

Run: python3 -m unittest tests.test_app_smoke -v
     or as part of: python3 -m unittest discover -s tests -v
"""
import http.client
import json
import pathlib
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import server  # noqa: E402


class RunningApp(unittest.TestCase):
    """Boot the real handler on an ephemeral port and talk HTTP to it."""

    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", path)
        res = conn.getresponse()
        body = res.read()
        conn.close()
        return res.status, body

    def get_json(self, path):
        status, body = self.get(path)
        return status, json.loads(body)

    def test_the_app_loads_at_least_100_people(self):
        status, mode = self.get_json("/api/mode")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(
            mode["localPlayers"], 100,
            "the Pickleheads snapshot loaded fewer than 100 players; "
            f"localError={mode.get('localError')!r} localFile={mode.get('localFile')!r}")
        self.assertIsNone(mode["localError"])

    def test_random_players_endpoint_returns_50_people(self):
        status, data = self.get_json("/api/random?count=50")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["hits"]), 50)
        self.assertEqual(len({h["name"] for h in data["hits"]}), 50)
        self.assertTrue(all(h["source"] == "pickleheads" for h in data["hits"]))

    def test_suggest_finds_william(self):
        status, data = self.get_json("/api/suggest?q=william")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(data["hits"]), 1)
        self.assertEqual(data["hits"][0]["name"], "William C.")

    def test_search_returns_local_hits_for_william(self):
        status, data = self.get_json("/api/search?q=william")
        self.assertEqual(status, 200)
        names = [h["name"] for h in data["local"]]
        self.assertIn("William C.", names)

    def test_search_returns_all_lazy_tiers(self):
        status, data = self.get_json("/api/search?q=w")
        self.assertEqual(status, 200)
        names = [h["name"] for h in data["local"]]
        self.assertGreaterEqual(len(names), 80)
        self.assertTrue(names[0].lower().startswith("w"))
        self.assertTrue(any("drew" in n.lower() for n in names))
        status, data = self.get_json("/api/search?q=billiam")
        self.assertEqual(status, 200)
        self.assertEqual(data["local"][0]["name"], "William C.")

    def test_browse_endpoint_filters_the_snapshot(self):
        status, data = self.get_json("/api/browse?min=4.5&limit=50")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(data["total"], 1)
        self.assertTrue(all(h["rating"] >= 4.5 for h in data["hits"]))
        status, data = self.get_json("/api/browse?group=Fremont%20DUPR%20Club&limit=5")
        self.assertEqual(status, 200)
        self.assertTrue(all("Fremont DUPR Club" in h["groups"] for h in data["hits"]))

    def test_home_page_is_served_with_the_player_grid(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        html = body.decode("utf-8")
        self.assertIn("East Bay Dupr Search", html)
        self.assertIn('id="pgrid"', html)
        self.assertNotIn("Pickleheads", html)
        self.assertIn('class="topbar"', html)
        self.assertIn('id="filters"', html)
        self.assertIn('id="fgroup"', html)
        self.assertIn('id="fratedSeg"', html)
        self.assertIn('id="rslider"', html)
        self.assertNotIn('class="sidenav"', html)
        for fn in ("function playerCard", "function liveCard",
                   "function renderGrid", "function loadRandom",
                   "function applyFilters", "function rsRender",
                   "function renderSearchResults", "MutationObserver"):
            self.assertIn(fn, html)
        self.assertIn('id="rsMin"', html)
        self.assertIn('id="rsMax"', html)
        self.assertIn('id="browseBody"', html)
        self.assertNotIn('id="fsectionSeg"', html)


if __name__ == "__main__":
    unittest.main()
