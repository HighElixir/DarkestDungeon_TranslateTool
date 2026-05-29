"""Tests for insert_missing_target_entries operation."""
from __future__ import annotations

import tempfile
import os
from pathlib import Path

import pytest

from translate_helper.operations.xml_tasks.insert_missing import insert_missing_target_entries


def _write_xml(path: str, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'  <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines += ["  </language>", "</root>"]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def _read_entry_order(path: str, lang_id: str) -> list[str]:
    from translate_helper.core.xml import find_language, iter_entries_with_id, load_tree
    tree = load_tree(path)
    lang_el = find_language(tree.getroot(), lang_id)
    return [str(e.get("id")) for e in iter_entries_with_id(lang_el)]


class TestInsertMissingTargetEntries:
    def test_inserts_all_missing(self, tmp_path):
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        _write_xml(src, "english", [("A", "a"), ("B", "b"), ("C", "c")])
        _write_xml(tgt, "japanese", [("A", "ja-a")])

        n, warns = insert_missing_target_entries(tgt, src, "japanese", "english", backup=False)

        assert n == 2
        assert warns == []
        order = _read_entry_order(tgt, "japanese")
        assert order == ["A", "B", "C"]

    def test_inserts_at_source_order_position(self, tmp_path):
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        # source order: A B C D
        _write_xml(src, "english", [("A", "a"), ("B", "b"), ("C", "c"), ("D", "d")])
        # target has A and D only
        _write_xml(tgt, "japanese", [("A", "ja-a"), ("D", "ja-d")])

        n, _ = insert_missing_target_entries(tgt, src, "japanese", "english", backup=False)

        assert n == 2
        order = _read_entry_order(tgt, "japanese")
        # B should come after A, C after B, D stays last
        assert order == ["A", "B", "C", "D"]

    def test_inserts_selected_subset(self, tmp_path):
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        _write_xml(src, "english", [("A", "a"), ("B", "b"), ("C", "c")])
        _write_xml(tgt, "japanese", [("A", "ja-a")])

        n, _ = insert_missing_target_entries(
            tgt, src, "japanese", "english",
            entries_to_insert={("B", 1)},
            backup=False,
        )

        assert n == 1
        order = _read_entry_order(tgt, "japanese")
        assert "A" in order and "B" in order
        assert "C" not in order

    def test_no_missing_returns_zero(self, tmp_path):
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        _write_xml(src, "english", [("A", "a"), ("B", "b")])
        _write_xml(tgt, "japanese", [("A", "ja-a"), ("B", "ja-b")])

        n, warns = insert_missing_target_entries(tgt, src, "japanese", "english", backup=False)

        assert n == 0
        assert warns == []

    def test_backup_created(self, tmp_path):
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        _write_xml(src, "english", [("A", "a"), ("B", "b")])
        _write_xml(tgt, "japanese", [("A", "ja-a")])

        insert_missing_target_entries(tgt, src, "japanese", "english", backup=True)

        assert Path(tgt + ".bak").exists()

    def test_inserted_entry_copies_source_text(self, tmp_path):
        from translate_helper.core.xml import find_language, iter_entries_with_id, load_tree
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        _write_xml(src, "english", [("A", "source text here")])
        _write_xml(tgt, "japanese", [])

        insert_missing_target_entries(tgt, src, "japanese", "english", backup=False)

        tree = load_tree(tgt)
        lang_el = find_language(tree.getroot(), "japanese")
        entries = list(iter_entries_with_id(lang_el))
        assert len(entries) == 1
        assert (entries[0].text or "") == "source text here"

    def test_prepend_when_no_anchor(self, tmp_path):
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        # B in source comes before C
        _write_xml(src, "english", [("B", "b"), ("C", "c")])
        # target has C but not B
        _write_xml(tgt, "japanese", [("C", "ja-c")])

        n, _ = insert_missing_target_entries(tgt, src, "japanese", "english", backup=False)

        assert n == 1
        order = _read_entry_order(tgt, "japanese")
        assert order[0] == "B"
        assert order[1] == "C"

    def test_multiple_occurrences(self, tmp_path):
        """Handles duplicate IDs (multiple occurrences of same key)."""
        src = str(tmp_path / "src.xml")
        tgt = str(tmp_path / "tgt.xml")
        # Source has A twice
        _write_xml(src, "english", [("A", "a1"), ("A", "a2"), ("B", "b")])
        _write_xml(tgt, "japanese", [("A", "ja-a1")])

        n, _ = insert_missing_target_entries(tgt, src, "japanese", "english", backup=False)

        assert n == 2
        order = _read_entry_order(tgt, "japanese")
        assert order.count("A") == 2
        assert "B" in order
