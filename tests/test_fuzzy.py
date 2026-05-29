from __future__ import annotations

import unittest

from translate_helper.core.fuzzy import best_text_score, filter_strings, text_match_score


class FuzzyTests(unittest.TestCase):
    def test_substring_score_is_max(self):
        self.assertEqual(text_match_score("hello", "Say Hello World"), 100.0)

    def test_best_score(self):
        score = best_text_score("alpha", ["zzz", "ALPHA-beta", "qqq"])
        self.assertGreaterEqual(score, 100.0)

    def test_filter_strings_substring(self):
        items = ["aaa.xml", "bbb.xml", "alpha_events.xml"]
        filtered = filter_strings(items, "events")
        self.assertIn("alpha_events.xml", filtered)

    def test_filter_strings_no_query_returns_all(self):
        items = ["a", "b", "c"]
        self.assertEqual(filter_strings(items, ""), items)


if __name__ == "__main__":
    unittest.main()

