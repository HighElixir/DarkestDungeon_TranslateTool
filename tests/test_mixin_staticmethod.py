"""Regression test: detect class-level methods in mixin files that are missing
@staticmethod / @classmethod decorators when their first parameter is not self or cls.

This catches the bug pattern where method extraction during refactoring accidentally
drops the decorator, causing 'takes N positional arguments but N+1 were given' errors
at runtime when called as self.method(arg).
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

MIXINS_DIR = Path(__file__).parent.parent / "translate_helper" / "gui" / "mixins"
INNER_FUNC_PREFIXES = ("task", "do_", "on_", "_on_", "_run_", "_sync_", "worker")


def _is_likely_closure(name: str) -> bool:
    """Heuristic: well-known inner-function names used as closures inside methods."""
    closures = {"task", "worker", "progress_cb", "on_mt_error"}
    return name in closures


def find_missing_staticmethod(path: Path):
    """Return list of (line_no, method_name) for class-level methods missing decorator."""
    content = path.read_text(encoding="utf-8")
    lines = content.split("\n")
    issues = []
    for i, line in enumerate(lines):
        # Only 4-space indented (class-level) def lines
        m = re.match(r"    def (\w+)\(([^)]*)\)", line)
        if not m:
            continue
        method_name = m.group(1)
        params_raw = m.group(2).strip()
        first_param = params_raw.split(",")[0].strip().split(":")[0].strip() if params_raw else ""
        # If first param is self or cls, it's a normal instance/class method — OK
        if not first_param or first_param in ("self", "cls") or first_param.startswith("*"):
            continue
        # Likely a well-known closure name — skip
        if _is_likely_closure(method_name):
            continue
        # Check the previous non-blank line for decorator
        prev_line = ""
        for j in range(i - 1, max(i - 4, -1), -1):
            stripped = lines[j].strip()
            if stripped:
                prev_line = stripped
                break
        if prev_line not in ("@staticmethod", "@classmethod"):
            issues.append((i + 1, method_name))
    return issues


class MixinStaticMethodTest(unittest.TestCase):
    def test_no_missing_staticmethod_in_mixins(self):
        all_issues = []
        for py_file in sorted(MIXINS_DIR.glob("*.py")):
            issues = find_missing_staticmethod(py_file)
            for lineno, name in issues:
                all_issues.append(f"{py_file.name}:L{lineno}: def {name}() missing @staticmethod or @classmethod")
        if all_issues:
            self.fail(
                "Found class-level methods missing @staticmethod/@classmethod decorator:\n"
                + "\n".join(f"  {i}" for i in all_issues)
            )


if __name__ == "__main__":
    unittest.main()
