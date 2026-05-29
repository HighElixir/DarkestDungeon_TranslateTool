from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from translate_helper.core import app_paths


class AppPathTests(unittest.TestCase):
    def test_env_override_home(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            with patch.dict(os.environ, {app_paths.APP_HOME_ENV: td}, clear=False):
                home = app_paths.default_app_home()
                self.assertEqual(home, Path(td).resolve())

    def test_source_mode_uses_project_root(self):
        with patch.dict(os.environ, {app_paths.APP_HOME_ENV: ""}, clear=False):
            with patch.object(app_paths.sys, "frozen", False, create=True):
                with patch("translate_helper.core.app_paths.load_persisted_app_home", return_value=None):
                    self.assertEqual(app_paths.default_app_home(), app_paths.project_root().resolve())

    def test_frozen_mode_uses_appdata(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            with patch.dict(
                os.environ,
                {
                    app_paths.APP_HOME_ENV: "",
                    "APPDATA": td,
                },
                clear=False,
            ):
                with patch.object(app_paths.sys, "frozen", True, create=True):
                    with patch("translate_helper.core.app_paths.load_persisted_app_home", return_value=None):
                        expected = (Path(td) / app_paths.APP_NAME).resolve()
                        self.assertEqual(app_paths.default_app_home(), expected)

    def test_mod_pair_cache_file_path_under_cache_dir(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            with patch.dict(os.environ, {app_paths.APP_HOME_ENV: td}, clear=False):
                cache_file = app_paths.mod_pair_cache_file_path()
                self.assertEqual(cache_file, Path(td).resolve() / "cache" / "mod_pair_cache.json")
                self.assertTrue((Path(td).resolve() / "cache").exists())

    def test_rules_cache_file_path_under_cache_dir(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            with patch.dict(os.environ, {app_paths.APP_HOME_ENV: td}, clear=False):
                cache_file = app_paths.rules_cache_file_path()
                self.assertEqual(cache_file, Path(td).resolve() / "cache" / "rules_cache.json")
                self.assertTrue((Path(td).resolve() / "cache").exists())

    def test_generic_rules_file_path_under_cache_dir(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            with patch.dict(os.environ, {app_paths.APP_HOME_ENV: td}, clear=False):
                rules_file = app_paths.generic_rules_file_path()
                self.assertEqual(rules_file, Path(td).resolve() / "cache" / "translate_rules.json")
                self.assertTrue((Path(td).resolve() / "cache").exists())

    def test_persisted_home_is_used_when_env_not_set(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            with patch.dict(os.environ, {app_paths.APP_HOME_ENV: ""}, clear=False):
                with patch("translate_helper.core.app_paths.load_persisted_app_home", return_value=Path(td).resolve()):
                    home = app_paths.default_app_home()
                    self.assertEqual(home, Path(td).resolve())


if __name__ == "__main__":
    unittest.main()
