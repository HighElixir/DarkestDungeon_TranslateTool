from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from translate_helper.ui_poc.compare_data import collect_compare_rows_from_mods, filter_rows


def _write_xml(path: Path, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'    <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines.append("  </language>")
    lines.append("</root>")
    path.write_text("\n".join(lines), encoding="utf-8")


class UiPocCompareDataTests(unittest.TestCase):
    def test_collect_compare_rows_from_mods(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src_mod = root / "src_mod" / "localization"
            tgt_mod = root / "tgt_mod" / "localization"
            src_mod.mkdir(parents=True)
            tgt_mod.mkdir(parents=True)

            _write_xml(
                src_mod / "a.xml",
                "english",
                [("ID1", "hello"), ("ID2", "world"), ("ID3", "src-only")],
            )
            _write_xml(
                tgt_mod / "a.xml",
                "japanese",
                [("ID1", "hello"), ("ID2", "sekai"), ("ID4", "tgt-only")],
            )

            rows = collect_compare_rows_from_mods(
                source_mod_dir=str(src_mod.parent),
                target_mod_dir=str(tgt_mod.parent),
                source_lang="english",
                target_lang="japanese",
            )
            statuses = {r.status for r in rows}
            self.assertIn("same", statuses)
            self.assertIn("different", statuses)
            self.assertIn("missing_target", statuses)
            self.assertIn("missing_source", statuses)

    def test_filter_rows(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src_mod = root / "src_mod" / "localization"
            tgt_mod = root / "tgt_mod" / "localization"
            src_mod.mkdir(parents=True)
            tgt_mod.mkdir(parents=True)

            _write_xml(src_mod / "a.xml", "english", [("SHOWMAN", "ShowMan")])
            _write_xml(tgt_mod / "a.xml", "japanese", [("SHOWMAN", "ショーマン")])
            rows = collect_compare_rows_from_mods(
                source_mod_dir=str(src_mod.parent),
                target_mod_dir=str(tgt_mod.parent),
                source_lang="english",
                target_lang="japanese",
            )
            hits = filter_rows(rows, "showman")
            self.assertGreaterEqual(len(hits), 1)


if __name__ == "__main__":
    unittest.main()

