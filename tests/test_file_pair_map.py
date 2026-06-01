from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from translate_helper.gui.mixins.workspace_mixin import WorkspaceMixin


class _Var:
    def __init__(self, value: str = "") -> None:
        self._value = value

    def get(self) -> str:
        return self._value


class _DummyWorkspace(WorkspaceMixin):
    def __init__(self, translated_mod_dir: Path) -> None:
        self.var_translated_mod_dir = _Var(str(translated_mod_dir))
        self._te_xml_all = ["custom_target.xml", "orphan_source.xml"]
        self._te_target_xml_all = ["custom_target.xml"]
        self._te_source_xml_all = ["original_source.xml", "orphan_source.xml"]

    def _te_use_all_xml(self) -> bool:
        return True


class FilePairMapTests(unittest.TestCase):
    def test_all_xml_pairs_prioritize_file_pair_map(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            translated_mod_dir = Path(td)
            (translated_mod_dir / "file_pair_map.json").write_text(
                json.dumps(
                    {"custom_target.xml": "original_source.xml"},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            dummy = _DummyWorkspace(translated_mod_dir)
            pairs = dummy._get_active_te_xml_pairs()

            self.assertEqual(
                pairs,
                [
                    ("original_source.xml -> custom_target.xml", "original_source.xml", "custom_target.xml"),
                    ("orphan_source.xml", "orphan_source.xml", "orphan_source.xml"),
                ],
            )


if __name__ == "__main__":
    unittest.main()
