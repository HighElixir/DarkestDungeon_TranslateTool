from __future__ import annotations

import unittest
from pathlib import Path

from translate_helper.operations.autocp.fs_utils import is_workshop_path


class AutoCpFsUtilsTests(unittest.TestCase):
    def test_is_workshop_path_true(self):
        p = Path(r"E:\SteamLibrary\steamapps\workshop\content\262060\123456789")
        self.assertTrue(is_workshop_path(p))

    def test_is_workshop_path_false(self):
        p = Path(r"E:\SteamLibrary\steamapps\common\DarkestDungeon\mods\SomeMod")
        self.assertFalse(is_workshop_path(p))


if __name__ == "__main__":
    unittest.main()

