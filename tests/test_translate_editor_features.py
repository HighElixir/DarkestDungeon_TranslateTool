from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from translate_helper.translate_editor.compare import build_compare_rows
from translate_helper.translate_editor.mt import MTProviderConfig, apply_machine_translation_to_target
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
