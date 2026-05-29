from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from translate_helper.core.i18n import load_ui_catalog


def _recover_mojibake(text: str) -> str | None:
    try:
        recovered = text.encode("latin1").decode("utf-8")
    except Exception:
        return None
    return recovered if recovered != text else None


class I18nCatalogTests(unittest.TestCase):
    def test_lang_json_files_do_not_contain_mojibake(self):
        lang_dir = Path("resources/lang")
        for name in ("ja", "en", "aliases"):
            data = json.loads((lang_dir / f"{name}.json").read_text(encoding="utf-8"))
            for key, value in data.items():
                self.assertIsNone(_recover_mojibake(str(key)), f"{name}.json key is mojibake: {key!r}")
                self.assertIsNone(
                    _recover_mojibake(str(value)),
                    f"{name}.json value is mojibake for key {key!r}: {value!r}",
                )

    def test_load_ui_catalog_supports_id_and_legacy_lookup(self):
        ja = load_ui_catalog("ja")
        en = load_ui_catalog("en")
        self.assertEqual(ja["ready_run_task_log"], "準備OK！ 処理を実行してね。\n")
        self.assertEqual(en["ready_run_task_log"], "Ready. Run a task.\n")
        self.assertEqual(ja["準備OK！ 処理を実行してね。\n"], "準備OK！ 処理を実行してね。\n")
        self.assertEqual(en["準備OK！ 処理を実行してね。\n"], "Ready. Run a task.\n")
        self.assertEqual(ja["error_msg"], "エラー")
        self.assertEqual(en["error_msg"], "Error")

    def test_python_sources_do_not_use_legacy_japanese_i18n_keys(self):
        key_pattern = re.compile(r'_t\((["\'])(?P<key>(?:\\.|(?!\1).)*)\1')
        for path in Path("translate_helper").rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            for match in key_pattern.finditer(text):
                key = match.group("key")
                self.assertFalse(
                    any(ord(ch) > 127 for ch in key),
                    f"legacy i18n key remains in {path}: {key!r}",
                )

    def test_translate_helper_sources_do_not_leave_direct_japanese_strings(self):
        for path in Path("translate_helper").rglob("*.py"):
            for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                has_japanese = any(ord(ch) > 127 for ch in line)
                if not has_japanese:
                    continue
                if "default=" in line or line.strip().startswith("#") or '"""' in line:
                    continue
                self.fail(f"direct Japanese UI string remains in {path}:{i}: {line}")


if __name__ == "__main__":
    unittest.main()
