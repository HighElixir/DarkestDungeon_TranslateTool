from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from translate_helper.translate_editor.rules import (
    ensure_glossary_json,
    resolve_glossary_json_path,
    search_glossary_terms,
    upsert_glossary_term,
)


class GlossaryTermsTests(unittest.TestCase):
    def test_glossary_create_and_upsert(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            mod_dir = Path(td) / "translated_mod"
            mod_dir.mkdir(parents=True, exist_ok=True)

            glossary_path = resolve_glossary_json_path(str(mod_dir))
            ensured = ensure_glossary_json(glossary_path)
            self.assertTrue(Path(ensured).exists())

            created, _ = upsert_glossary_term(
                path=glossary_path,
                source_text="ShowMan",
                target_text="ショーマン",
            )
            self.assertTrue(created)

            created2, _ = upsert_glossary_term(
                path=glossary_path,
                source_text="ShowMan",
                target_text="ショウマン",
            )
            self.assertFalse(created2)

            hits = search_glossary_terms(glossary_path, needle="show")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0].pattern, "ShowMan")
            self.assertEqual(hits[0].replacement, "ショウマン")


if __name__ == "__main__":
    unittest.main()

