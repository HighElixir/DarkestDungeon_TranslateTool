from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional

APP_NAME = "DD TranslateHelper"
APP_HOME_ENV = "DD_TRANSLATEHELPER_HOME"
APP_HOME_FILE_NAME = "app_home.json"


def project_root() -> Path:
    """Repository/package root for source (non-frozen) runs."""
    return Path(__file__).resolve().parents[2]


def _appdata_base_dir() -> Path:
    appdata = os.getenv("APPDATA", "").strip()
    if appdata:
        return Path(appdata).resolve()
    return (Path.home() / "AppData" / "Roaming").resolve()


def _global_state_dir() -> Path:
    p = (_appdata_base_dir() / APP_NAME).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def app_home_config_file_path() -> Path:
    return _global_state_dir() / APP_HOME_FILE_NAME


def load_persisted_app_home() -> Optional[Path]:
    p = app_home_config_file_path()
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    raw = str(data.get("app_home", "")).strip() if isinstance(data, dict) else ""
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def persist_app_home(path: str | Path) -> Path:
    resolved = Path(path).expanduser().resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    cfg = app_home_config_file_path()
    cfg.write_text(
        json.dumps({"app_home": str(resolved)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return resolved


def clear_persisted_app_home() -> None:
    cfg = app_home_config_file_path()
    if cfg.exists():
        cfg.unlink()


def is_frozen() -> bool:
    """True when running from a frozen executable (PyInstaller, etc.)."""
    return bool(getattr(sys, "frozen", False))


def default_app_home() -> Path:
    """Writable app home directory selected by runtime mode.

    Priority:
    1) DD_TRANSLATEHELPER_HOME (explicit override)
    2) %APPDATA%/DD TranslateHelper (frozen executable)
    3) project root (source/dev run)
    """
    override = os.getenv(APP_HOME_ENV, "").strip()
    if override:
        return Path(override).expanduser().resolve()

    persisted = load_persisted_app_home()
    if persisted is not None:
        return persisted

    if is_frozen():
        return (_appdata_base_dir() / APP_NAME).resolve()

    return project_root().resolve()


def ensure_app_home() -> Path:
    home = default_app_home()
    home.mkdir(parents=True, exist_ok=True)
    return home


def settings_file_path() -> Path:
    p = ensure_app_home() / "settings"
    p.mkdir(parents=True, exist_ok=True)
    return p / "settings.json"


def env_file_path() -> Path:
    p = ensure_app_home() / "settings"
    p.mkdir(parents=True, exist_ok=True)
    return p / ".env"


def legacy_settings_file_path() -> Path:
    return ensure_app_home() / "settings.json"


def legacy_env_file_path() -> Path:
    return ensure_app_home() / ".env"


def cache_dir_path() -> Path:
    p = ensure_app_home() / "cache"
    p.mkdir(parents=True, exist_ok=True)
    return p


def mod_pair_cache_file_path() -> Path:
    return cache_dir_path() / "mod_pair_cache.json"


def rules_cache_file_path() -> Path:
    return cache_dir_path() / "rules_cache.json"


def generic_rules_file_path() -> Path:
    return cache_dir_path() / "translate_rules.json"
