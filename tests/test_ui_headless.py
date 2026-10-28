"""End to end UI checks in a real headless Chromium (Playwright).

Skipped unless Playwright and its Chromium are installed, so the plain
unittest run stays dependency free. These cover the flows that once
broke silently while the Python suite kept passing: the random grid
rendering, the rating slider dragging, search landing in the grid
without opening a profile, and a profile opening on card click.
"""
import os
import pathlib
import subprocess
import sys
import time
import unittest
import urllib.request

try:
    from playwright.sync_api import sync_playwright
    HAVE_PW = True
except Exception:
    HAVE_PW = False

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = 8159


@unittest.skipUnless(HAVE_PW, "Playwright is not installed")
class UiHeadlessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, PORT=str(PORT))
        cls.srv = subprocess.Popen(
            [sys.executable, str(ROOT / "src" / "server.py")],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=1)
                break
            except Exception:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.srv.terminate()

    def test_grid_slider_search_and_profile(self):
        errors = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://localhost:{PORT}/")
            page.wait_for_timeout(1000)
            self.assertEqual(page.locator("#pgrid .pcard").count(), 50)

            box = page.locator("#rslider").bounding_box()
            tmax = page.locator("#rsMax").bounding_box()
            cx, cy = tmax["x"] + tmax["width"] / 2, tmax["y"] + tmax["height"] / 2
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx - box["width"] * 0.25, cy, steps=8)
            page.mouse.up()
            page.wait_for_timeout(200)
            self.assertEqual(page.locator("#frangeVal").inner_text(), "2.0 to 6.5")
            page.click("#fclear")
            page.wait_for_timeout(500)

            page.fill("#q", "w")
            page.wait_for_timeout(500)
            self.assertTrue(page.locator("#suggest").is_visible())
            page.keyboard.press("Enter")
            page.wait_for_timeout(900)
            self.assertIn("Search results", page.locator("#gridTitle").inner_text())
            self.assertGreaterEqual(page.locator("#pgrid .pcard").count(), 80)
            self.assertTrue(page.locator("#browseBody").is_visible())
            grid_box = page.locator("#pgrid").bounding_box()
            card_box = page.locator("#pgrid .pcard").first.bounding_box()
            self.assertLessEqual(card_box["width"], grid_box["width"] * 0.3)

            page.locator("#pgrid .pcard").first.click()
            page.wait_for_timeout(700)
            self.assertTrue(page.locator("#out .prof").is_visible())
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
