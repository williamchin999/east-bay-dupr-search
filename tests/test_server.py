"""Offline checks for the normalisation layer. Run: python3 -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import server  # noqa: E402


class PartnerShape(unittest.TestCase):
    RAW = {
        "id": "XOME32", "fullName": "John Doe", "firstName": "John", "lastName": "Doe",
        "age": 24, "gender": "MALE",
        "ratings": {
            "singles": "4.125", "doubles": "2.864",
            "isSinglesReliable": True, "isDoublesReliable": False,
            "singlesReliabilityScore": 92, "doublesReliabilityScore": 41,
            "singlesHalfLife": 15.05, "doublesHalfLife": 20.14,
        },
        "performance": {
            "singles": {"win": 12, "loss": 21, "total": 33},
            "doubles": {"win": 3, "loss": 1, "total": 4},
        },
    }

    def test_fields(self):
        p = server.normalise_player(self.RAW)
        self.assertEqual(p["name"], "John Doe")
        self.assertEqual(p["id"], "XOME32")
        self.assertEqual(p["singles"]["rating"], "4.125")
        self.assertFalse(p["singles"]["provisional"])
        self.assertTrue(p["doubles"]["provisional"])  # from isDoublesReliable False
        self.assertEqual(p["doubles"]["provisionalSource"], "reliableFlag")
        self.assertFalse(p["doubles"]["provisionalInferred"])
        self.assertEqual(p["performance"]["singles"]["total"], 33)

    def test_career_high_from_metrics(self):
        raw = {"fullName": "John Doe", "ratings": {"doubles": "4.100"},
               "metrics": {"statistics": {"doubles": {"careerHigh": "4.500"},
                                          "singles": {"careerHigh": "4.250"}}}}
        p = server.normalise_player(raw)
        self.assertEqual(p["careerHigh"]["doubles"], "4.500")
        self.assertEqual(p["careerHigh"]["singles"], "4.250")

    def test_provisional_ratings_object_fills_nr(self):
        raw = {"fullName": "New Player", "ratings": {
            "singles": "NR", "doubles": "NR",
            "provisionalRatings": {"singlesRating": 3.0, "doublesRating": 3.5}}}
        p = server.normalise_player(raw)
        self.assertEqual(p["doubles"]["rating"], "3.500")
        self.assertTrue(p["singles"]["provisional"])


class ConsumerShape(unittest.TestCase):
    def test_verified_wins_when_not_provisional(self):
        raw = {"fullName": "Avery Sample", "ratings": {
            "doubles": "4.512", "doublesVerified": "4.498", "doublesProvisional": False,
            "singles": "NR", "singlesProvisional": True,
            "doublesReliabilityScore": 87}}
        p = server.normalise_player(raw)
        self.assertEqual(p["doubles"]["rating"], "4.498")
        self.assertEqual(p["singles"]["rating"], "NR")
        self.assertTrue(p["singles"]["provisional"])

    def test_flat_search_hit_shape(self):
        raw = {"fullName": "Flat Hit", "doubles": "3.25", "singles": "3.1",
               "doublesProvisional": True, "singlesProvisional": True}
        p = server.normalise_player(raw)
        self.assertEqual(p["doubles"]["rating"], "3.250")

    def test_heuristic_is_labelled_inferred(self):
        raw = {"fullName": "Old Payload", "ratings": {"doubles": "4.0", "doublesReliabilityScore": 30}}
        p = server.normalise_player(raw)
        self.assertTrue(p["doubles"]["provisional"])
        self.assertTrue(p["doubles"]["provisionalInferred"])


class MatchShapes(unittest.TestCase):
    def test_consumer_match(self):
        m = {"matchId": 1, "eventDate": "2026-10-18", "eventFormat": "DOUBLES",
             "teams": [{"player1": {"fullName": "A One"}, "player2": {"fullName": "A Two"},
                        "game1": 11, "game2": 9, "game3": 11, "winner": True},
                       {"player1": {"fullName": "B One"}, "player2": {"fullName": "B Two"},
                        "game1": 8, "game2": 11, "game3": 5, "winner": False}]}
        out = server.normalise_match(m)
        self.assertEqual(out["teams"][0]["names"], ["A One", "A Two"])
        self.assertEqual(out["teams"][0]["games"], [11, 9, 11])
        self.assertTrue(out["teams"][0]["winner"])

    def test_partner_match(self):
        m = {"matchId": 12345, "matchDate": 1705276800000, "matchFormat": "DOUBLES",
             "displayString": "League night",
             "rating": {"preDoublesRating": 3.8, "postDoublesRating": 3.85,
                        "doublesRatingChange": 0.05,
                        "preSinglesRating": 4.25, "postSinglesRating": 4.3,
                        "singlesRatingChange": 0.05}}
        out = server.normalise_match(m)
        self.assertEqual(out["date"], "2024-01-15")
        self.assertEqual(out["ratingChange"], 0.05)
        self.assertEqual(out["postRating"], 3.85)
        self.assertEqual(out["teams"], [])


class Utilities(unittest.TestCase):
    def test_mode_without_credentials_is_local(self):
        # No credentials in the test environment: the Pickleheads snapshot
        # is the data source; there is no fictional sample data.
        self.assertEqual(server.MODE, "local")
        self.assertFalse(server.LIVE)

    def test_rating_history_sort(self):
        rows = [{"date": "2026-10-11", "doubles": 4.5}, {"date": "2026-09-27", "doubles": 4.4}]
        out = server.normalise_rating_history(rows)
        self.assertEqual(out[0]["date"], "2026-09-27")


if __name__ == "__main__":
    unittest.main()
