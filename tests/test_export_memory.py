from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from translate_helper.translate_editor.export_memory import (
    collect_memory_rows_from_mod_pair,
    collect_memory_rows_from_xml,
    write_memory_tmx,
    write_memory_tsv,
)


def _write_sample_xml(path: Path, lang_id: str = "japanese") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                '<?xml version="1.0" encoding="utf-8"?>',
                "<root>",
                f'  <language id="{lang_id}">',
                "    <!--原文：Hello-->",
                '    <entry id="id_a"><![CDATA[こんにちは]]></entry>',
                "    <!--原文：World-->",
                '    <entry id="id_b"><![CDATA[世界]]></entry>',
                "  </language>",
                "</root>",
            ]
        ),
        encoding="utf-8",
    )


def _write_source_xml(path: Path, lang_id: str = "english") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                '<?xml version="1.0" encoding="utf-8"?>',
                "<root>",
                f'  <language id="{lang_id}">',
                '    <entry id="id_a"><![CDATA[Hello]]></entry>',
                '    <entry id="id_b"><![CDATA[World]]></entry>',
                "  </language>",
                "</root>",
            ]
        ),
        encoding="utf-8",
    )


class ExportMemoryTests(unittest.TestCase):
    def test_collect_rows_from_xml(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            p = Path(td) / "a.xml"
            _write_sample_xml(p)
            lang, rows = collect_memory_rows_from_xml(str(p))
            self.assertEqual(lang, "japanese")
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0].source_text, "Hello")
            self.assertEqual(rows[0].target_text, "こんにちは")

    def test_collect_and_write_tsv_tmx(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src_mod = root / "source_mod"
            tgt_mod = root / "translated_mod"
            src_xml = src_mod / "localization" / "sample.xml"
            tgt_xml = tgt_mod / "localization" / "sample.xml"
            _write_source_xml(src_xml)
            _write_sample_xml(tgt_xml)

            rows = collect_memory_rows_from_mod_pair(
                source_mod_dir=str(src_mod),
                translated_mod_dir=str(tgt_mod),
                source_lang="english",
                target_lang="japanese",
            )
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0].source_text, "Hello")
            self.assertEqual(rows[0].target_text, "こんにちは")

            tsv = root / "out.tsv"
            tmx = root / "out.tmx"
            tsv_path = write_memory_tsv(rows, str(tsv))
            tmx_path = write_memory_tmx(rows, str(tmx), source_lang="en")

            self.assertEqual(Path(tsv_path), tsv.resolve())
            self.assertEqual(Path(tmx_path), tmx.resolve())
            tsv_lines = tsv.read_text(encoding="utf-8").splitlines()
            self.assertEqual(tsv_lines[0], "Hello\tこんにちは")
            text = tmx.read_text(encoding="utf-8")
            self.assertIn("<tmx version=\"1.4\">", text)
            self.assertIn("xml:lang=\"en\"", text)
            self.assertIn("xml:lang=\"japanese\"", text)


if __name__ == "__main__":
    unittest.main()
