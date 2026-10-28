"""Tests for the local Pickleheads snapshot search (no network, no real data)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import server  # noqa: E402

SAMPLE = [
    {"n": "William C.", "r": 4.05, "d": "4.05 DUPR", "l": 1, "g": "Group A", "s": "leader"},
    {"n": "William C.", "r": 4.05, "d": "4.05 DUPR", "l": 1, "g": "Group B", "s": "member"},
    {"n": "William M.", "r": 4.0, "d": "4.0 DUPR", "l": 1, "g": "Group A", "s": "member"},
    {"n": "Willow Z.", "r": 3.5, "d": "3.5 DUPR", "l": 1, "g": "Group A", "s": "member"},
    {"n": "Steve L.", "r": 4.96, "d": "4.96 DUPR", "l": 1, "g": "Group B", "s": "member"},
    {"n": "Steve C.", "r": 4.38, "d": "4.38 DUPR", "l": 1, "g": "Group B", "s": "member"},
    {"n": "Steve C.", "r": 3.49, "d": "3.49 DUPR", "l": 1, "g": "Group A", "s": "member"},
    {"n": "No Rating", "r": None, "d": None, "l": 0, "g": "Group A", "s": "member"},
]

INDEX = server.build_local_index(SAMPLE)


class LocalIndexTests(unittest.TestCase):
    def test_aggregation_merges_groups_and_keeps_entries(self):
        agg = INDEX["William C."]
        self.assertEqual(agg["groups"], ["Group A", "Group B"])
        self.assertEqual(len(agg["entries"]), 2)
        self.assertEqual(agg["bestRating"], 4.05)

    def test_best_rating_picks_the_higher_entry(self):
        self.assertEqual(INDEX["Steve C."]["bestRating"], 4.38)
        self.assertEqual(INDEX["Steve C."]["bestDisplay"], "4.38 DUPR")

    def test_rank_exact_match_first(self):
        hits = server.rank_local("william c.", index=INDEX)
        self.assertEqual(hits[0]["name"], "William C.")

    def test_rank_prefix_orders_by_rating(self):
        hits = server.rank_local("will", index=INDEX)
        self.assertEqual([h["name"] for h in hits],
                         ["William C.", "William M.", "Willow Z."])

    def test_rank_token_prefix_matches_partial_name(self):
        hits = server.rank_local("will c", index=INDEX)
        self.assertEqual(hits[0]["name"], "William C.")

    def test_rank_no_match_returns_empty(self):
        self.assertEqual(server.rank_local("zzzz", index=INDEX), [])

    def test_unrated_player_still_found(self):
        hits = server.rank_local("no rating", index=INDEX)
        self.assertEqual(len(hits), 1)
        self.assertIsNone(hits[0]["bestRating"])

    def test_single_letter_starts_with_first_then_contains(self):
        entries = [
            {"n": "Walt D.", "r": 3.9, "d": "3.9 DUPR", "l": 1, "g": "Group A", "s": "member"},
            {"n": "John Wu", "r": 4.9, "d": "4.9 DUPR", "l": 1, "g": "Group A", "s": "member"},
            {"n": "Andrew B.", "r": 4.5, "d": "4.5 DUPR", "l": 1, "g": "Group A", "s": "member"},
            {"n": "Matthew R.", "r": 4.1, "d": "4.1 DUPR", "l": 1, "g": "Group A", "s": "member"},
            {"n": "Bob S.", "r": 5.0, "d": "5.0 DUPR", "l": 1, "g": "Group A", "s": "member"},
        ]
        idx = server.build_local_index(entries)
        names = [h["name"] for h in server.rank_local("w", index=idx, limit=10)]
        # Starts with W first, then a word starting with W, then names that
        # only contain a W somewhere. Bob S. has no W and never appears,
        # even with the highest rating in the list.
        self.assertEqual(names, ["Walt D.", "John Wu", "Andrew B.", "Matthew R."])

    def test_rank_fuzzy_match_tolerates_a_typo(self):
        hits = server.rank_local("willaim", index=INDEX)
        self.assertEqual(hits[0]["name"], "William C.")

    def test_lazy_match_billiam_finds_william(self):
        hits = server.rank_local("billiam", index=INDEX)
        self.assertEqual(hits[0]["name"], "William C.")

    def test_nickname_bill_finds_william(self):
        names = [h["name"] for h in server.rank_local("bill", index=INDEX)]
        self.assertIn("William C.", names)

    def test_suggest_mixes_lazy_tiers(self):
        entries = [
            {"n": "Walt D.", "r": 3.9, "d": "3.9 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "Wanda K.", "r": 4.1, "d": "4.1 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "Wayne P.", "r": 4.3, "d": "4.3 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "Will R.", "r": 4.0, "d": "4.0 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "Wim S.", "r": 3.8, "d": "3.8 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "Wyn T.", "r": 3.7, "d": "3.7 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "John Wu", "r": 4.9, "d": "4.9 DUPR", "l": 1, "g": "G", "s": "member"},
            {"n": "Andrew B.", "r": 4.5, "d": "4.5 DUPR", "l": 1, "g": "G", "s": "member"},
        ]
        index = server.build_local_index(entries)
        names = [h["name"] for h in server.suggest("w", limit=8, index=index)]
        # Six names start with w, but the dropdown still reaches the
        # word start tier (John Wu) and the contains tier (Andrew B.).
        self.assertEqual(names[0], "Wayne P.")
        self.assertEqual(names[5], "John Wu")
        self.assertEqual(names[6], "Andrew B.")
        self.assertLess(names.index("John Wu"), names.index("Andrew B."))

    def test_browse_filters_by_group_and_rating(self):
        hits, total = server.browse_players(group="Group A", index=INDEX, limit=50)
        self.assertEqual(total, 5)
        self.assertTrue(all("Group A" in h["groups"] for h in hits))
        hits, total = server.browse_players(min_rating=4.2, index=INDEX, limit=50)
        self.assertEqual([h["name"] for h in hits], ["Steve L.", "Steve C."])
        hits, total = server.browse_players(rated="unrated", index=INDEX, limit=50)
        self.assertEqual([h["name"] for h in hits], ["No Rating"])

    def test_browse_sorts_and_pages(self):
        hits, total = server.browse_players(sort="name", index=INDEX, limit=3)
        self.assertEqual(total, 6)
        self.assertEqual([h["name"] for h in hits],
                         ["No Rating", "Steve C.", "Steve L."])
        hits, _ = server.browse_players(sort="rating_asc", index=INDEX, limit=50)
        self.assertIsNone(hits[-1]["rating"])

    def test_random_players_are_distinct_and_capped(self):
        hits = server.random_local(3, index=INDEX)
        self.assertEqual(len(hits), 3)
        self.assertEqual(len({h["name"] for h in hits}), 3)
        self.assertTrue(all(h["source"] == "pickleheads" for h in hits))
        capped = server.random_local(50, index=INDEX)
        self.assertEqual(len(capped), len(INDEX))

    def test_random_fifty_from_the_bundled_snapshot(self):
        hits = server.random_local(50)
        self.assertEqual(len(hits), 50)
        self.assertEqual(len({h["name"] for h in hits}), 50)

    def test_suggest_uses_only_the_snapshot(self):
        self.assertEqual(server.suggest("zxqwv"), [])
        hits = server.suggest("william")
        self.assertTrue(hits)
        self.assertTrue(all(h["source"] == "pickleheads" for h in hits))

    def test_bundled_snapshot_is_loaded(self):
        # The real snapshot ships with the repo: 1,338 unique player names.
        self.assertEqual(len(server.LOCAL_INDEX), 1338)
        self.assertEqual(server.LOCAL_INDEX["William C."]["bestRating"], 4.05)
        self.assertEqual(len(server.LOCAL_INDEX["William C."]["groups"]), 2)


if __name__ == "__main__":
    unittest.main()
