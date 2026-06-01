import re
from pathlib import Path

from .app_paths import env_file_path, legacy_env_file_path

# Optional override for tests.
ENV_FILE: Path | None = None
_ENV_LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")
_SAFE_VALUE_RE = re.compile(r"^[A-Za-z0-9_./:-]+$")


def _env_file() -> Path:
    if isinstance(ENV_FILE, Path):
        return ENV_FILE
    return env_file_path()


def load_env_values() -> dict[str, str]:
    primary = _env_file()
    fallback = legacy_env_file_path()
    candidate = primary if primary.exists() else fallback
    if not candidate.exists():
        return {}
    try:
        lines = _read_text_lines(candidate)
    except OSError:
        return {}
    out: dict[str, str] = {}
    for raw in lines:
        m = _ENV_LINE_RE.match(raw)
        if not m:
            continue
        key = m.group(1)
        out[key] = _parse_env_value(m.group(2))
    return out


def read_env_value(key: str, default: str = "") -> str:
    return load_env_values().get(key, default)


def write_env_value(key: str, value: str) -> None:
    normalized = key.strip()
    if not normalized:
        raise ValueError("env key is empty")

    env_path = _env_file()
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines = _read_text_lines(env_path) if env_path.exists() else []
    new_line = f"{normalized}={_format_env_value(value)}"
    replaced = False
    out_lines = []

    for raw in lines:
        m = _ENV_LINE_RE.match(raw)
        if m and m.group(1) == normalized:
            if not replaced:
                out_lines.append(new_line)
                replaced = True
            continue
        out_lines.append(raw)

    if not replaced:
        out_lines.append(new_line)

    text = "\n".join(out_lines)
    if text and not text.endswith("\n"):
        text += "\n"
    _atomic_write_text(env_path, text)


def _read_text_lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8-sig").splitlines()


def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{path.stat().st_ino if path.exists() else 'new'}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _parse_env_value(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if len(text) >= 2 and text[0] == text[-1] == '"':
        inner = text[1:-1]
        return inner.replace("\\\"", "\"").replace("\\\\", "\\")
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1]
    return text


def _format_env_value(value: str) -> str:
    text = (value or "").replace("\r\n", "\n").replace("\n", "\\n")
    if text == "":
        return ""
    if _SAFE_VALUE_RE.fullmatch(text):
        return text
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
