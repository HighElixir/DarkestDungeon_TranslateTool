import json
from typing import Any

from pathlib import Path

from .app_paths import legacy_settings_file_path, settings_file_path

# Optional override for tests.
SETTINGS_FILE: Path | None = None


def _settings_file() -> Path:
    if isinstance(SETTINGS_FILE, Path):
        return SETTINGS_FILE
    return settings_file_path()


def load_settings() -> dict[str, Any]:
    primary = _settings_file()
    fallback = legacy_settings_file_path()
    candidate = primary if primary.exists() else fallback
    if not candidate.exists():
        return {}
    try:
        return json.loads(candidate.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(data: dict[str, Any]) -> None:
    target = _settings_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = target.with_name(f".{target.name}.{target.stat().st_ino if target.exists() else 'new'}.tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(target)
