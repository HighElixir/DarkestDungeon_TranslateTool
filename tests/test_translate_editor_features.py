from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from translate_helper.translate_editor.compare import build_compare_rows
from translate_helper.translate_editor.mt import MTProviderConfig, apply_machine_translation_to_target
from translate_helper.gui.autocomplete import build_editor_filter_suggestions
from translate_helper.gui.mixins.editor_mixin import EditorMixin
from translate_helper.gui.mixins.run_ops_mixin import RunOpsMixin
from translate_helper.gui.mixins.settings_paths import SettingsPathMixin
from translate_helper.translate_editor.rules import (
    apply_rules_to_target_xml,
    load_rule_definitions_from_json,
    preview_rules_on_target_xml,
    recover_missing_cdata_in_target_xml,
)


def _write_xml(path: Path, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'    <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines.append("  </language>")
    lines.append("</root>")
    path.write_text("\n".join(lines), encoding="utf-8")


class _DummyEditorMtApp(RunOpsMixin, EditorMixin):
    def __init__(self) -> None:
        self._editor_rows_all = [
            {
                "key": "dummy.xml::A::1",
                "xml_path": "dummy.xml",
                "file_name": "dummy.xml",
                "sid": "A",
                "occurrence": 1,
                "source_text": "hello",
                "status": "different",
                "text": "existing translation",
            }
        ]
        self._editor_original_values = {"dummy.xml::A::1": "existing translation"}
        self._editor_dirty_values = {}
        self._editor_key_order_by_xml = {"dummy.xml": ["dummy.xml::A::1"]}
        self._editor_undo_stack = []
        self._editor_redo_stack = []
        self._editor_selected_key = ""
        self._editor_suspend_auto_apply = False
        self._editor_auto_apply_job = None
        self.ent_editor_inline = None
        self._logs = []

    def _cancel_editor_auto_apply_job(self) -> None:
        return None

    def _cancel_editor_inline_edit(self) -> None:
        return None

    def _refresh_editor_preview(self) -> None:
        return None

    def _focus_editor_row_by_key(self, key: str) -> None:
        self._editor_selected_key = key

    def _log(self, message: str) -> None:
        self._logs.append(message)

    def _is_skip_marked(self, *_args, **_kwargs) -> bool:
        return False


class _DummyVar:
    def __init__(self, value: str) -> None:
        self._value = value

    def get(self) -> str:
        return self._value


class _DummyFilterApp(EditorMixin):
    def __init__(self, rows: list[dict[str, object]], query: str, threshold: float = 72.0) -> None:
        self._editor_rows_all = rows
        self.var_editor_filter = _DummyVar(query)
        self._threshold = threshold

    def _editor_fuzzy_threshold_value(self) -> float:
        return self._threshold


class TranslateEditorFeatureTests(unittest.TestCase):
    def test_compare_rows_statuses(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            _write_xml(src, "english", [("A", "hello"), ("B", "world"), ("B", "again")])
            _write_xml(tgt, "japanese", [("A", "hello"), ("B", "w0rld")])

            rows = build_compare_rows(
                source_file=str(src),
                source_lang="english",
                target_file=str(tgt),
                target_lang="japanese",
            )
            by = {r.status: 0 for r in rows}
            for r in rows:
                by[r.status] = by.get(r.status, 0) + 1

            self.assertEqual(by.get("same", 0), 1)
            self.assertEqual(by.get("different", 0), 1)
            self.assertEqual(by.get("missing_target", 0), 1)

    def test_editor_blank_target_status_is_distinct(self):
        self.assertEqual(EditorMixin._derive_editor_status("hello", ""), "blank_target")
        self.assertEqual(EditorMixin._derive_editor_status("hello", "   "), "blank_target")
        self.assertEqual(EditorMixin._derive_editor_status("hello", "bonjour"), "different")

    def test_editor_filter_suggestions_include_blank_target(self):
        suggestions = build_editor_filter_suggestions("status:bl", len("status:bl"))
        replacements = [item[1] for item in suggestions]
        self.assertIn("status:blank_target", replacements)

    def test_editor_filter_suggestions_support_comma_chains(self):
        suggestions = build_editor_filter_suggestions("status:same,bl", len("status:same,bl"))
        replacements = [item[1] for item in suggestions]
        self.assertIn("status:same,blank_target", replacements)

    def test_editor_filter_parse_supports_multiple_terms_and_status_tokens(self):
        include_terms, exclude_terms, include_status, exclude_status = EditorMixin._parse_editor_filter_query(
            "hero boss -stub status:blank_target,different -status:missing_source"
        )
        self.assertEqual(include_terms, ["hero", "boss"])
        self.assertEqual(exclude_terms, ["stub"])
        self.assertEqual(include_status, {"blank_target", "different"})
        self.assertEqual(exclude_status, {"missing_source"})

    def test_editor_filter_allows_multiple_conditions(self):
        rows = [
            {
                "file_name": "ui.xml",
                "sid": "hero_title",
                "source_text": "Darkest hero",
                "text": "",
                "status": "blank_target",
            },
            {
                "file_name": "ui.xml",
                "sid": "hero_stub",
                "source_text": "Darkest hero stub",
                "text": "",
                "status": "blank_target",
            },
            {
                "file_name": "battle.xml",
                "sid": "boss_title",
                "source_text": "Boss intro",
                "text": "translated",
                "status": "different",
            },
        ]
        app = _DummyFilterApp(rows, "hero -stub status:blank_target")
        filtered = app._filtered_editor_rows()
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["sid"], "hero_title")

    def test_editor_regex_replace_supports_source_and_target_tokens(self):
        match = re.search(r"(hero)", "target hero text")
        self.assertIsNotNone(match)
        assert match is not None
        replaced = EditorMixin._expand_editor_regex_replace(
            match,
            r"<\1>|${source}|${target}",
            source_text="source hero text",
            target_text="target hero text",
        )
        self.assertEqual(replaced, "<hero>|source hero text|target hero text")

    def test_editor_regex_replace_all_ignores_zero_width_tail_match(self):
        pattern = re.compile(r".*")
        replaced = EditorMixin._apply_editor_regex_replace_all(
            pattern,
            "Miria",
            "${source}",
            source_text="ミロン",
        )
        self.assertEqual(replaced, "ミロン")

    def test_editor_regex_search_token_blank_matches_only_blank_target(self):
        pattern = re.compile(EditorMixin._expand_editor_regex_search_tokens("${blank}"))
        self.assertIsNotNone(pattern.search(""))
        self.assertIsNotNone(pattern.search("   "))
        self.assertIsNone(pattern.search("Miria"))

    def test_storage_root_existing_entries_lists_settings_and_cache_children(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            (root / "settings").mkdir()
            (root / "cache").mkdir()
            (root / "settings" / "settings.json").write_text("{}", encoding="utf-8")
            (root / "cache" / "rules_cache.json").write_text("{}", encoding="utf-8")
            (root / "cache" / "nested").mkdir()

            entries = SettingsPathMixin._storage_root_existing_entries(root)
            self.assertIn("settings/settings.json", entries)
            self.assertIn("cache/rules_cache.json", entries)
            self.assertIn("cache/nested", entries)

    def test_rules_preview_and_apply(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            tgt = root / "tgt.xml"
            rules_file = root / "rules.json"
            out = root / "out.xml"

            _write_xml(tgt, "japanese", [("A", "foo bar"), ("B", "none")])
            rules_file.write_text(
                json.dumps(
                    {
                        "rules": [
                            {"pattern": "foo", "replacement": "baz", "mode": "plain"},
                            {"pattern": "b.r", "replacement": "qux", "mode": "regex"},
                        ]
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            rules = load_rule_definitions_from_json(str(rules_file))
            preview = preview_rules_on_target_xml(
                target_file=str(tgt), target_lang="japanese", rules=rules, limit=10
            )
            self.assertEqual(len(preview), 1)
            self.assertIn("baz", preview[0].after)

            changed_entries, total_replacements, dest = apply_rules_to_target_xml(
                target_file=str(tgt),
                target_lang="japanese",
                rules=rules,
                out_file=str(out),
            )
            self.assertEqual(changed_entries, 1)
            self.assertGreaterEqual(total_replacements, 2)
            self.assertEqual(Path(dest).resolve(), out.resolve())
            self.assertIn("baz qux", out.read_text(encoding="utf-8"))
            self.assertIn("<![CDATA[baz qux]]>", out.read_text(encoding="utf-8"))

    def test_mt_mock_apply(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            _write_xml(src, "english", [("A", "hello"), ("B", "world")])
            _write_xml(tgt, "japanese", [("A", ""), ("B", "")])

            translated, failed, dest = apply_machine_translation_to_target(
                source_file=str(src),
                source_lang="english",
                target_file=str(tgt),
                target_lang="japanese",
                provider_config=MTProviderConfig(provider="mock"),
                out_file=str(out),
                limit=1,
            )
            self.assertEqual(translated, 1)
            self.assertEqual(failed, 0)
            self.assertEqual(Path(dest).resolve(), out.resolve())
            xml = out.read_text(encoding="utf-8")
            self.assertIn("[english->japanese] hello", xml)

    def test_mt_gas_apply(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            _write_xml(src, "en", [("A", "Hello"), ("B", "World")])
            _write_xml(tgt, "ja", [("A", ""), ("B", "")])

            class _Resp:
                def __init__(self, body: str):
                    self._body = body

                def read(self):
                    return self._body.encode("utf-8")

                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

            def _fake_urlopen(req, timeout=60):
                _ = timeout
                qs = parse_qs(urlparse(req.full_url).query)
                self.assertEqual(qs.get("source", [""])[0], "en")
                self.assertEqual(qs.get("target", [""])[0], "ja")
                self.assertEqual(qs.get("token", [""])[0], "test-token")
                text = qs.get("text", [""])[0]
                if text == "Hello":
                    return _Resp('{"translation":"こんにちは"}')
                if text == "World":
                    return _Resp('{"translation":"世界"}')
                return _Resp('{"translation":""}')

            with patch("translate_helper.translate_editor.mt.urllib.request.urlopen", side_effect=_fake_urlopen):
                translated, failed, dest = apply_machine_translation_to_target(
                    source_file=str(src),
                    source_lang="en",
                    target_file=str(tgt),
                    target_lang="ja",
                    provider_config=MTProviderConfig(provider="gas", api_key="test-token"),
                    out_file=str(out),
                )

            self.assertEqual(translated, 2)
            self.assertEqual(failed, 0)
            self.assertEqual(Path(dest).resolve(), out.resolve())
            xml = out.read_text(encoding="utf-8")
            self.assertIn("こんにちは", xml)
            self.assertIn("世界", xml)

    def test_mt_deepl_apply_uses_sdk_and_lang_mapping(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            _write_xml(src, "english", [("A", "Hello"), ("B", "World")])
            _write_xml(tgt, "japanese", [("A", ""), ("B", "")])

            calls = []

            class _TextResult:
                def __init__(self, text: str):
                    self.text = text

            class _Translator:
                def __init__(self, auth_key: str, server_url=None):
                    calls.append(("init", auth_key, server_url))

                def translate_text(self, text, *, source_lang=None, target_lang=None, **kwargs):
                    calls.append(("translate", list(text), source_lang, target_lang, kwargs))
                    mapped = {"Hello": "こんにちは", "World": "世界"}
                    return [_TextResult(mapped.get(str(item), "")) for item in text]

            with patch("translate_helper.translate_editor.mt.deepl.Translator", _Translator):
                translated, failed, dest = apply_machine_translation_to_target(
                    source_file=str(src),
                    source_lang="english",
                    target_file=str(tgt),
                    target_lang="japanese",
                    provider_config=MTProviderConfig(
                        provider="deepl",
                        api_key="test-deepl-key",
                    ),
                    out_file=str(out),
                )

            self.assertEqual(translated, 2)
            self.assertEqual(failed, 0)
            self.assertEqual(Path(dest).resolve(), out.resolve())
            self.assertEqual(calls[0], ("init", "test-deepl-key", None))
            self.assertEqual(
                calls[1],
                ("translate", ["Hello"], "EN", "JA", {}),
            )
            self.assertEqual(
                calls[2],
                ("translate", ["World"], "EN", "JA", {}),
            )
            xml = out.read_text(encoding="utf-8")
            self.assertIn("こんにちは", xml)
            self.assertIn("世界", xml)

    def test_editor_mt_batch_overwrites_existing_text_and_undo_restores(self):
        app = _DummyEditorMtApp()
        app._apply_editor_mt_batch([("dummy.xml::A::1", "machine translated")], "deepl")

        self.assertEqual(app._editor_rows_all[0]["text"], "machine translated")
        self.assertEqual(app._editor_dirty_values["dummy.xml::A::1"], "machine translated")
        self.assertTrue(any("editor_applied=1" in log for log in app._logs))

        app.run_editor_undo()

        self.assertEqual(app._editor_rows_all[0]["text"], "existing translation")
        self.assertNotIn("dummy.xml::A::1", app._editor_dirty_values)

    def test_grouped_undo_does_not_swallow_later_manual_edit(self):
        app = _DummyEditorMtApp()
        app._apply_editor_mt_batch([("dummy.xml::A::1", "machine translated")], "deepl")
        app._apply_editor_value(
            "dummy.xml::A::1",
            "manual tweak",
            record_history=True,
            clear_redo=True,
        )

        app.run_editor_undo()
        self.assertEqual(app._editor_rows_all[0]["text"], "machine translated")

        app.run_editor_undo()
        self.assertEqual(app._editor_rows_all[0]["text"], "existing translation")

    def test_mt_gas_rejects_html_response(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            _write_xml(src, "en", [("A", "Hello")])
            _write_xml(tgt, "ja", [("A", "")])

            class _Resp:
                def __init__(self, body: str):
                    self._body = body

                def read(self):
                    return self._body.encode("utf-8")

                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

            def _fake_urlopen(req, timeout=60):
                _ = (req, timeout)
                return _Resp("<!doctype html><html><head></head><body>login</body></html>")

            with patch("translate_helper.translate_editor.mt.urllib.request.urlopen", side_effect=_fake_urlopen):
                translated, failed, dest = apply_machine_translation_to_target(
                    source_file=str(src),
                    source_lang="en",
                    target_file=str(tgt),
                    target_lang="ja",
                    provider_config=MTProviderConfig(provider="gas"),
                    out_file=str(out),
                )

            self.assertEqual(translated, 0)
            self.assertEqual(failed, 1)
            self.assertEqual(Path(dest).resolve(), out.resolve())
            xml = out.read_text(encoding="utf-8")
            self.assertNotIn("<!doctype html>", xml.lower())

    def test_mt_gas_skips_empty_source_text(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            _write_xml(src, "en", [("A", "   "), ("B", "")])
            _write_xml(tgt, "ja", [("A", ""), ("B", "")])

            def _fake_urlopen(req, timeout=60):
                _ = (req, timeout)
                raise AssertionError("empty source should not call GAS")

            with patch("translate_helper.translate_editor.mt.urllib.request.urlopen", side_effect=_fake_urlopen):
                translated, failed, dest = apply_machine_translation_to_target(
                    source_file=str(src),
                    source_lang="en",
                    target_file=str(tgt),
                    target_lang="ja",
                    provider_config=MTProviderConfig(provider="gas"),
                    out_file=str(out),
                )

            self.assertEqual(translated, 0)
            self.assertEqual(failed, 0)
            self.assertEqual(Path(dest).resolve(), out.resolve())

    def test_mt_gas_error_payload_counts_as_failed(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            src = root / "src.xml"
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            _write_xml(src, "en", [("A", "Hello")])
            _write_xml(tgt, "ja", [("A", "")])

            class _Resp:
                def __init__(self, body: str):
                    self._body = body

                def read(self):
                    return self._body.encode("utf-8")

                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

            def _fake_urlopen(req, timeout=60):
                _ = (req, timeout)
                return _Resp('{"ok":false,"error":"missing required params: text, source, target"}')

            with patch("translate_helper.translate_editor.mt.urllib.request.urlopen", side_effect=_fake_urlopen):
                translated, failed, dest = apply_machine_translation_to_target(
                    source_file=str(src),
                    source_lang="en",
                    target_file=str(tgt),
                    target_lang="ja",
                    provider_config=MTProviderConfig(provider="gas"),
                    out_file=str(out),
                )

            self.assertEqual(translated, 0)
            self.assertEqual(failed, 1)
            self.assertEqual(Path(dest).resolve(), out.resolve())

    def test_recover_missing_cdata_in_target_xml(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            tgt = root / "tgt.xml"
            out = root / "out.xml"
            tgt.write_text(
                "\n".join(
                    [
                        '<?xml version="1.0" encoding="utf-8"?>',
                        "<root>",
                        '  <language id="japanese">',
                        '    <entry id="A"><![CDATA[keep]]></entry>',
                        '    <entry id="B">plain</entry>',
                        '    <entry id="C"></entry>',
                        "  </language>",
                        "</root>",
                    ]
                ),
                encoding="utf-8",
            )

            wrapped, scanned, dest = recover_missing_cdata_in_target_xml(
                target_file=str(tgt),
                target_lang="japanese",
                out_file=str(out),
                include_empty=False,
            )
            self.assertEqual(wrapped, 1)
            self.assertEqual(scanned, 3)
            self.assertEqual(Path(dest).resolve(), out.resolve())
            xml = out.read_text(encoding="utf-8")
            self.assertIn('<entry id="A"><![CDATA[keep]]></entry>', xml)
            self.assertIn('<entry id="B"><![CDATA[plain]]></entry>', xml)
            self.assertIn('<entry id="C"/>', xml)


if __name__ == "__main__":
    unittest.main()
