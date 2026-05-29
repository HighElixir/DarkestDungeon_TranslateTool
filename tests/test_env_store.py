from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from translate_helper.core.env_store import read_env_value, write_env_value


class EnvStoreTests(unittest.TestCase):
    def test_write_and_read_env_value(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            env_file = Path(td) / ".env"
            with patch("translate_helper.core.env_store.ENV_FILE", env_file):
                write_env_value("OPENAI_API_KEY", "abc 123")
                write_env_value("DEEPL_API_KEY", "xyz")
                self.assertEqual(read_env_value("OPENAI_API_KEY"), "abc 123")
                self.assertEqual(read_env_value("DEEPL_API_KEY"), "xyz")
                text = env_file.read_text(encoding="utf-8")
                self.assertIn('OPENAI_API_KEY="abc 123"', text)
                self.assertIn("DEEPL_API_KEY=xyz", text)

    def test_update_existing_env_key(self):
        tmp_root = Path.cwd() / ".tmp_tests"
        tmp_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(tmp_root)) as td:
            env_file = Path(td) / ".env"
            env_file.write_text(
                "\n".join(
                    [
                        "# comment",
                        "OPENAI_API_KEY=old",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            with patch("translate_helper.core.env_store.ENV_FILE", env_file):
                write_env_value("OPENAI_API_KEY", "new-value")
                self.assertEqual(read_env_value("OPENAI_API_KEY"), "new-value")
                lines = env_file.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[0], "# comment")
                self.assertEqual(lines[1], "OPENAI_API_KEY=new-value")


if __name__ == "__main__":
    unittest.main()

