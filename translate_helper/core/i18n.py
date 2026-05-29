from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from .app_paths import ensure_app_home, project_root


class LocalizedError(RuntimeError):
    def __init__(self, key: str, *, default: str, **kwargs: object) -> None:
        self.key = str(key)
        self.default = str(default)
        self.kwargs = {str(k): str(v) for k, v in kwargs.items()}
        try:
            message = self.default.format(**self.kwargs)
        except Exception:
            message = self.default
        super().__init__(message)


def _load_lang_json(path: Path) -> Dict[str, str]:
    if not path.exists() or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    out: Dict[str, str] = {}
    for k, v in data.items():
        key = str(k)
        val = str(v)
        out[key] = val
    return out


def _load_lang_aliases(path: Path) -> Dict[str, str]:
    if not path.exists() or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    out: Dict[str, str] = {}
    for legacy_key, catalog_id in data.items():
        out[str(legacy_key)] = str(catalog_id)
    return out


def load_ui_catalog(lang: str = "ja") -> Dict[str, str]:
    """Load UI catalog with layered fallback.

    Priority (later overrides earlier):
    1) resources/lang/ja.json
    2) resources/lang/{lang}.json
    3) <app_home>/settings/lang/ja.json
    4) <app_home>/settings/lang/{lang}.json
    """
    target = str(lang or "").strip().lower() or "ja"
    app_home = ensure_app_home()
    project_lang_dir = (project_root() / "resources" / "lang").resolve()
    user_lang_dir = (app_home / "settings" / "lang").resolve()

    ordered_catalogs = [
        project_lang_dir / "ja.json",
        project_lang_dir / f"{target}.json",
        user_lang_dir / "ja.json",
        user_lang_dir / f"{target}.json",
    ]
    ordered_aliases = [
        project_lang_dir / "aliases.json",
        user_lang_dir / "aliases.json",
    ]
    catalog: Dict[str, str] = {}
    for p in ordered_catalogs:
        catalog.update(_load_lang_json(p))
    aliases: Dict[str, str] = {}
    for p in ordered_aliases:
        aliases.update(_load_lang_aliases(p))
    for legacy_key, catalog_id in aliases.items():
        if legacy_key in catalog:
            continue
        value = catalog.get(catalog_id)
        if value is not None:
            catalog[legacy_key] = value
    return catalog
