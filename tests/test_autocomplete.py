"""Tests for the autocomplete suggestions provider."""
from __future__ import annotations

import unittest

from translate_helper.gui.autocomplete import build_editor_filter_suggestions


class AutocompleteSuggestionsTests(unittest.TestCase):
    # ------------------------------------------------------------------
    # Helper
    # ------------------------------------------------------------------
    def _repls(self, text: str, cursor: int | None = None):
        if cursor is None:
            cursor = len(text)
        return [r for _, r, _ in build_editor_filter_suggestions(text, cursor)]

    # ------------------------------------------------------------------
    # "status:" keyword suggestion
    # ------------------------------------------------------------------
    def test_partial_status_keyword_suggests_prefix(self):
        self.assertIn("status:", self._repls("s"))
        self.assertIn("status:", self._repls("st"))
        self.assertIn("status:", self._repls("sta"))
        self.assertIn("status:", self._repls("statu"))
        self.assertIn("status:", self._repls("status"))

    def test_negative_partial_keyword_suggests_neg_prefix(self):
        self.assertIn("-status:", self._repls("-s"))
        self.assertIn("-status:", self._repls("-status"))

    def test_empty_token_returns_no_suggestions(self):
        self.assertEqual([], self._repls(""))
        self.assertEqual([], self._repls(" "))

    # ------------------------------------------------------------------
    # Full status value suggestions
    # ------------------------------------------------------------------
    def test_status_colon_suggests_all_values(self):
        repls = self._repls("status:")
        self.assertIn("status:same", repls)
        self.assertIn("status:different", repls)
        self.assertIn("status:missing_target", repls)  # now valid: read-only rows from source
        self.assertIn("status:missing_source", repls)

    def test_status_colon_partial_filters_values(self):
        repls = self._repls("status:s")
        self.assertIn("status:same", repls)
        self.assertNotIn("status:different", repls)

    def test_status_colon_missing_filters(self):
        repls = self._repls("status:missing_")
        self.assertIn("status:missing_target", repls)
        self.assertIn("status:missing_source", repls)
        self.assertNotIn("status:same", repls)

    def test_negative_status_values(self):
        repls = self._repls("-status:")
        self.assertIn("-status:same", repls)
        self.assertIn("-status:different", repls)

    # ------------------------------------------------------------------
    # Token position in multi-token query
    # ------------------------------------------------------------------
    def test_second_token_triggers_suggestion(self):
        text = "hello status:s"
        repls = self._repls(text)
        self.assertIn("status:same", repls)
        # Ensure replacement start is after the space, not at 0
        results = build_editor_filter_suggestions(text, len(text))
        token_start = results[0][0]
        self.assertEqual(token_start, text.rfind(" ") + 1)

    def test_cursor_mid_token_uses_correct_position(self):
        text = "status:same"
        cursor = len("status:s")  # cursor after "s" in "same"
        repls = self._repls(text, cursor)
        self.assertIn("status:same", repls)

    # ------------------------------------------------------------------
    # No spurious suggestions
    # ------------------------------------------------------------------
    def test_unrelated_word_returns_no_suggestions(self):
        self.assertEqual([], self._repls("hello"))
        self.assertEqual([], self._repls("missing"))  # not prefixed with "status:"

    def test_completed_token_returns_no_suggestions(self):
        # Cursor is after a space, new token is empty → no suggestions
        text = "status:same "
        self.assertEqual([], self._repls(text))


if __name__ == "__main__":
    unittest.main()
