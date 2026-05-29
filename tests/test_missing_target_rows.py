"""Tests for missing_target row generation in the editor load logic."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


def _write_xml(path: Path, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'    <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines.append("  </language>")
    lines.append("</root>")
    path.write_text("\n".join(lines), encoding="utf-8")


def _build_editor_rows(src_path: Path, tgt_path: Path) -> list[dict]:
    """Replicate the editor load logic to produce rows including missing_target entries."""
    from translate_helper.core.xml import find_language, iter_entries_with_id, load_tree

    src_map: dict[str, list[str]] = {}
    src_tree = load_tree(str(src_path))
    src_lang_el = find_language(src_tree.getroot(), "english")
    for entry in iter_entries_with_id(src_lang_el):
        sid = str(entry.get("id") or "").strip()
        if sid:
            src_map.setdefault(sid, []).append(entry.text or "")

    tgt_tree = load_tree(str(tgt_path))
    tgt_lang_el = find_language(tgt_tree.getroot(), "japanese")

    p_key = str(tgt_path.resolve())
    rows: list[dict] = []
    seen: dict[str, int] = {}

    for entry in iter_entries_with_id(tgt_lang_el):
        sid = str(entry.get("id") or "").strip()
        if not sid:
            continue
        seen[sid] = seen.get(sid, 0) + 1
        occ = seen[sid]
        original = entry.text or ""
        key = f"{p_key}::{sid}::{occ}"
        src_list = src_map.get(sid, [])
        source_text = src_list[occ - 1] if occ - 1 < len(src_list) else ""
        status = (
            "missing_source"
            if not source_text
            else ("same" if source_text == original else "different")
        )
        rows.append(
            {
                "key": key,
                "file_name": tgt_path.name,
                "sid": sid,
                "occurrence": occ,
                "source_text": source_text,
                "status": status,
                "text": original,
            }
        )

    # missing_target: source SIDs not in target
    for src_sid, src_texts in src_map.items():
        tgt_count = seen.get(src_sid, 0)
        for i, src_text in enumerate(src_texts[tgt_count:], start=tgt_count + 1):
            missing_key = f"missing::{p_key}::{src_sid}::{i}"
            rows.append(
                {
                    "key": missing_key,
                    "file_name": tgt_path.name,
                    "sid": src_sid,
                    "occurrence": i,
                    "source_text": src_text,
                    "status": "missing_target",
                    "text": "",
                }
            )

    return rows


class MissingTargetRowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(
            dir=str(Path.cwd() / ".tmp_tests")
        )
        self.root = Path(self._tmp.name)
        Path.cwd().joinpath(".tmp_tests").mkdir(exist_ok=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _make_xmls(
        self,
        src_entries: list[tuple[str, str]],
        tgt_entries: list[tuple[str, str]],
    ) -> tuple[Path, Path]:
        src = self.root / "src.xml"
        tgt = self.root / "tgt.xml"
        _write_xml(src, "english", src_entries)
        _write_xml(tgt, "japanese", tgt_entries)
        return src, tgt

    # ------------------------------------------------------------------
    # Basic missing_target detection
    # ------------------------------------------------------------------
    def test_no_missing_when_all_present(self):
        src, tgt = self._make_xmls([("A", "hello"), ("B", "world")], [("A", "こんにちは"), ("B", "世界")])
        rows = _build_editor_rows(src, tgt)
        missing = [r for r in rows if r["status"] == "missing_target"]
        self.assertEqual(len(missing), 0)

    def test_one_missing_target(self):
        # Source has A and B; target only has A → B is missing_target
        src, tgt = self._make_xmls([("A", "hello"), ("B", "world")], [("A", "こんにちは")])
        rows = _build_editor_rows(src, tgt)
        missing = [r for r in rows if r["status"] == "missing_target"]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["sid"], "B")
        self.assertEqual(missing[0]["source_text"], "world")
        self.assertEqual(missing[0]["text"], "")

    def test_missing_target_key_has_missing_prefix(self):
        src, tgt = self._make_xmls([("A", "hello"), ("X", "extra")], [("A", "あ")])
        rows = _build_editor_rows(src, tgt)
        missing = [r for r in rows if r["status"] == "missing_target"]
        self.assertEqual(len(missing), 1)
        self.assertTrue(missing[0]["key"].startswith("missing::"))

    def test_multiple_occurrences_partial_missing(self):
        # Source has B twice; target has B only once → second B is missing_target
        src, tgt = self._make_xmls(
            [("B", "first"), ("B", "second")],
            [("B", "最初")],
        )
        rows = _build_editor_rows(src, tgt)
        missing = [r for r in rows if r["status"] == "missing_target"]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["sid"], "B")
        self.assertEqual(missing[0]["occurrence"], 2)
        self.assertEqual(missing[0]["source_text"], "second")

    def test_all_entries_missing(self):
        # Target is empty → all source entries are missing_target
        src, tgt = self._make_xmls([("A", "a"), ("B", "b"), ("C", "c")], [])
        rows = _build_editor_rows(src, tgt)
        missing = [r for r in rows if r["status"] == "missing_target"]
        self.assertEqual(len(missing), 3)

    # ------------------------------------------------------------------
    # Non-missing rows are unaffected
    # ------------------------------------------------------------------
    def test_same_and_different_rows_preserved(self):
        src, tgt = self._make_xmls(
            [("A", "hello"), ("B", "world")],
            [("A", "hello"), ("B", "CHANGED")],
        )
        rows = _build_editor_rows(src, tgt)
        statuses = {r["status"] for r in rows}
        self.assertIn("same", statuses)
        self.assertIn("different", statuses)
        self.assertNotIn("missing_target", statuses)

    # ------------------------------------------------------------------
    # Pseudo-key safety (simulating _apply_editor_value guard)
    # ------------------------------------------------------------------
    def test_missing_key_starts_with_missing_prefix(self):
        src, tgt = self._make_xmls([("Z", "last")], [])
        rows = _build_editor_rows(src, tgt)
        for r in rows:
            if r["status"] == "missing_target":
                self.assertTrue(r["key"].startswith("missing::"), r["key"])


if __name__ == "__main__":
    unittest.main()
