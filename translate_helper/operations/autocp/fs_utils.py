from __future__ import annotations

from pathlib import Path

from ...core.i18n import LocalizedError
from .constants import LOC2_FILES


def is_workshop_path(path: Path) -> bool:
    return "workshop" in str(path).lower().replace("/", "\\")


def ensure_dir(path: Path, key: str, *, default: str) -> None:
    if not path.exists() or not path.is_dir():
        raise LocalizedError(key, default=default, path=path)


def clean_loc2_files(path: Path) -> None:
    for name in LOC2_FILES:
        p = path / name
        if p.exists():
            p.unlink()
