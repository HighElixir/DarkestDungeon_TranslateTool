from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from translate_helper.operations.autocp.runner import LocalizationTimeoutError
from translate_helper.translate_editor.workflows import run_translate_editor_autocp


def _write_xml(path: Path, lang_id: str, entries: list[tuple[str, str]]) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<root>", f'  <language id="{lang_id}">']
    for sid, text in entries:
        lines.append(f'    <entry id="{sid}"><![CDATA[{text}]]></entry>')
    lines.append("  </language>")
    lines.append("</root>")
    path.write_text("\n".join(lines), encoding="utf-8")


class TranslateEditorWorkflowTests(unittest.TestCase):
    def test_workflow_validation_error(self):
        with self.assertRaises(ValueError):
            run_translate_editor_autocp(dd_root="", translated_mod_dir="", source_mod_dir="")

    def test_workflow_autocp_end_to_end(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            dd_root = root / "DarkestDungeon"
            translated_mod = root / "translated_mod"
            source_mod = root / "source_mod"

            (dd_root / "_windows" / "win32").mkdir(parents=True)
            (translated_mod / "localization").mkdir(parents=True)
            (source_mod / "localization").mkdir(parents=True)

            exe = dd_root / "_windows" / "win32" / "localization.exe"
            exe.write_text("dummy", encoding="utf-8")

            translated_xml = translated_mod / "localization" / "a.xml"
            source_xml = source_mod / "localization" / "a.xml"
            _write_xml(translated_xml, "japanese", [("A", "こんにちは")])
            _write_xml(source_xml, "english", [("A", "hello")])

            def fake_execute(exe_path, cwd, timeout_sec):
                _ = (exe_path, timeout_sec)
                self.assertEqual(Path(cwd).resolve(), source_xml.parent.resolve())
                Path(cwd, "japanese.loc2").write_bytes(b"loc2")
                return 0, "ok", "", 0.2

            with patch("translate_helper.operations.autocp.runner._execute_localization", new=fake_execute):
                result = run_translate_editor_autocp(
                    dd_root=str(dd_root),
                    translated_mod_dir=str(translated_mod),
                    source_mod_dir=str(source_mod),
                    target_xml_path=str(translated_xml),
                    source_xml_path=str(source_xml),
                )

            out_loc2 = Path(result["output_loc2"])
            self.assertTrue(out_loc2.exists())
            self.assertEqual(result["steam_mode"], "0")
            self.assertIn("elapsed_sec", result)
            self.assertIn("exe_elapsed_sec", result)
            source_after = source_xml.read_text(encoding="utf-8")
            self.assertIn('language id="english"', source_after)
            self.assertFalse((source_xml.parent / "a.xml.autocp_bak").exists())
            self.assertEqual(sorted(p.name for p in source_xml.parent.glob("*.xml")), ["a.xml"])

    def test_workflow_autocp_with_loc2_prefix(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            dd_root = root / "DarkestDungeon"
            translated_mod = root / "translated_mod"
            source_mod = root / "source_mod"

            (dd_root / "_windows" / "win32").mkdir(parents=True)
            (translated_mod / "localization").mkdir(parents=True)
            (source_mod / "localization").mkdir(parents=True)

            exe = dd_root / "_windows" / "win32" / "localization.exe"
            exe.write_text("dummy", encoding="utf-8")

            translated_xml = translated_mod / "localization" / "a.xml"
            source_xml = source_mod / "localization" / "a.xml"
            _write_xml(translated_xml, "japanese", [("A", "こんにちは")])
            _write_xml(source_xml, "english", [("A", "hello")])

            def fake_execute(exe_path, cwd, timeout_sec):
                _ = (exe_path, timeout_sec)
                Path(cwd, "japanese.loc2").write_bytes(b"loc2")
                return 0, "ok", "", 0.2

            with patch("translate_helper.operations.autocp.runner._execute_localization", new=fake_execute):
                result = run_translate_editor_autocp(
                    dd_root=str(dd_root),
                    translated_mod_dir=str(translated_mod),
                    source_mod_dir=str(source_mod),
                    target_xml_path=str(translated_xml),
                    source_xml_path=str(source_xml),
                    loc2_prefix="ScourgeJa",
                )

            out_loc2 = Path(result["output_loc2"])
            self.assertEqual(out_loc2.name, "ScourgeJa_japanese.loc2")
            self.assertTrue(out_loc2.exists())

    def test_workflow_autocp_uses_target_lang_loc2(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            dd_root = root / "DarkestDungeon"
            translated_mod = root / "translated_mod"
            source_mod = root / "source_mod"

            (dd_root / "_windows" / "win32").mkdir(parents=True)
            (translated_mod / "localization").mkdir(parents=True)
            (source_mod / "localization").mkdir(parents=True)

            exe = dd_root / "_windows" / "win32" / "localization.exe"
            exe.write_text("dummy", encoding="utf-8")

            translated_xml = translated_mod / "localization" / "a.xml"
            source_xml = source_mod / "localization" / "a.xml"
            _write_xml(translated_xml, "english", [("A", "hello")])
            _write_xml(source_xml, "english", [("A", "hello")])

            def fake_execute(exe_path, cwd, timeout_sec):
                _ = (exe_path, timeout_sec)
                Path(cwd, "english.loc2").write_bytes(b"loc2-en")
                return 0, "ok", "", 0.2

            with patch("translate_helper.operations.autocp.runner._execute_localization", new=fake_execute):
                result = run_translate_editor_autocp(
                    dd_root=str(dd_root),
                    translated_mod_dir=str(translated_mod),
                    source_mod_dir=str(source_mod),
                    target_xml_path=str(translated_xml),
                    source_xml_path=str(source_xml),
                    target_lang="english",
                )

            out_loc2 = Path(result["output_loc2"])
            self.assertEqual(out_loc2.name, "english.loc2")
            self.assertTrue(out_loc2.exists())

    def test_workflow_autocp_timeout_error(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            root = Path(td)
            dd_root = root / "DarkestDungeon"
            translated_mod = root / "translated_mod"
            source_mod = root / "source_mod"

            (dd_root / "_windows" / "win32").mkdir(parents=True)
            (translated_mod / "localization").mkdir(parents=True)
            (source_mod / "localization").mkdir(parents=True)

            exe = dd_root / "_windows" / "win32" / "localization.exe"
            exe.write_text("dummy", encoding="utf-8")

            translated_xml = translated_mod / "localization" / "a.xml"
            source_xml = source_mod / "localization" / "a.xml"
            _write_xml(translated_xml, "japanese", [("A", "こんにちは")])
            _write_xml(source_xml, "english", [("A", "hello")])

            def fake_execute(exe_path, cwd, timeout_sec):
                _ = exe_path
                raise LocalizationTimeoutError(
                    timeout_sec=timeout_sec,
                    cwd=Path(cwd),
                    stdout="partial stdout",
                    stderr="partial stderr",
                    elapsed_sec=float(timeout_sec),
                )

            with patch("translate_helper.operations.autocp.runner._execute_localization", new=fake_execute):
                with self.assertRaises(RuntimeError) as ctx:
                    run_translate_editor_autocp(
                        dd_root=str(dd_root),
                        translated_mod_dir=str(translated_mod),
                        source_mod_dir=str(source_mod),
                        target_xml_path=str(translated_xml),
                        source_xml_path=str(source_xml),
                        exe_timeout_sec=1,
                    )
            msg = str(ctx.exception)
            self.assertIn("タイムアウト", msg)
            self.assertIn("stdout_log=", msg)
            self.assertIn("stderr_log=", msg)


if __name__ == "__main__":
    unittest.main()
