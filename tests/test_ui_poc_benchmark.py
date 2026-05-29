from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from translate_helper.ui_poc.benchmark import run_compare_benchmark


def _write_xml(path: Path, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'    <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines.append("  </language>")
    lines.append("</root>")
    path.write_text("\n".join(lines), encoding="utf-8")


class UiPocBenchmarkTests(unittest.TestCase):
    def test_run_compare_benchmark(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src_loc = root / "src_mod" / "localization"
            tgt_loc = root / "tgt_mod" / "localization"
            src_loc.mkdir(parents=True)
            tgt_loc.mkdir(parents=True)

            _write_xml(src_loc / "a.xml", "english", [("A", "hello"), ("B", "stress")])
            _write_xml(tgt_loc / "a.xml", "japanese", [("A", "hello"), ("B", "ストレス")])

            result = run_compare_benchmark(
                source_mod_dir=str(src_loc.parent),
                target_mod_dir=str(tgt_loc.parent),
                source_lang="english",
                target_lang="japanese",
                target_rows=1000,
                view_rows=300,
            )
            self.assertGreaterEqual(int(result.get("rows_loaded", 0)), 1)
            self.assertEqual(int(result.get("rows_bench", 0)), 1000)
            self.assertIn("total_sec", result)
            self.assertIn("search_sec", result)


if __name__ == "__main__":
    unittest.main()

