from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from translate_helper.gui.mixins.editor_io_mixin import EditorIOMixin


def _write_xml(path: Path, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'    <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines.append("  </language>")
    lines.append("</root>")
    path.write_text("\n".join(lines), encoding="utf-8")


class _Var:
    def __init__(self, value: str = "") -> None:
        self._value = value

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = value


class _DummyEditor(EditorIOMixin):
    def __init__(self, translated_mod: Path, source_mod: Path) -> None:
        self.var_target_lang = _Var("japanese")
        self.var_source_lang = _Var("english")
        self.var_translated_mod_dir = _Var(str(translated_mod))
        self.var_source_mod_dir = _Var(str(source_mod))
        self.var_target_file = _Var("")
        self.var_source_file = _Var("")
        self._editor_dirty_values = {}
        self._editor_original_values = {}
        self._editor_key_order_by_xml = {}
        self._editor_tgt_to_src_info = {}
        self._editor_undo_stack = []
        self._editor_redo_stack = []
        self._editor_rows_all = []
        self._te_target_xml_all = ["b.xml"]
        self._te_xml_all = ["a.xml", "b.xml"]
        self._te_loaded_translated_mod = str(translated_mod.resolve())
        self._te_loaded_source_mod = str(source_mod.resolve())

    def _confirm_editor_unsaved_changes(self, **_kwargs):
        return True

    def run_editor_apply_current(self):
        return None

    def _te_use_all_xml(self) -> bool:
        return True

    def _load_translate_editor_folders(self, confirm_unsaved: bool = True):
        _ = confirm_unsaved
        return None

    def _get_active_te_xml_pairs(self):
        return [(name, name, name) for name in self._te_xml_all]

    def _language_candidates(self, lang: str, _available_langs):
        return [lang]

    def _load_skip_mod(self):
        return None

    def _is_skip_marked(self, *_args, **_kwargs) -> bool:
        return False

    def _refresh_editor_preview(self):
        return None

    def _log(self, _message: str):
        return None

    @staticmethod
    def _derive_editor_status(source_text: str, target_text: str) -> str:
        if not source_text:
            return "missing_source"
        if not target_text:
            return "untranslated"
        return "same" if source_text == target_text else "different"


class AllXmlIdMatchingTests(unittest.TestCase):
    def test_all_xml_load_matches_ids_across_different_file_names(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            translated_mod = root / "translated_mod" / "localization"
            source_mod = root / "source_mod" / "localization"
            translated_mod.mkdir(parents=True)
            source_mod.mkdir(parents=True)

            _write_xml(source_mod / "a.xml", "english", [("SHARED_ID", "hello from source")])
            _write_xml(translated_mod / "b.xml", "japanese", [("SHARED_ID", "こんにちは")])

            dummy = _DummyEditor(translated_mod.parent, source_mod.parent)
            dummy.run_editor_load_targets()

            rows = dummy._editor_rows_all
            normal_rows = [r for r in rows if not str(r.get("key", "")).startswith("missing::")]
            missing_rows = [r for r in rows if str(r.get("status", "")) == "missing_target"]

            self.assertEqual(len(normal_rows), 1)
            self.assertEqual(normal_rows[0]["file_name"], "b.xml")
            self.assertEqual(normal_rows[0]["sid"], "SHARED_ID")
            self.assertEqual(normal_rows[0]["source_text"], "hello from source")
            self.assertEqual(len(missing_rows), 0)


if __name__ == "__main__":
    unittest.main()
