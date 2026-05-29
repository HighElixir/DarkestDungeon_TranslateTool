from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import ttk
from typing import Callable, List, Literal, Sequence

DND_AVAILABLE = False
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore

    DND_AVAILABLE = True
except Exception:
    DND_AVAILABLE = False


class BaseApp(tk.Tk):
    """Fallback root window when tkinterdnd2 is not available."""


if DND_AVAILABLE:

    class DndApp(TkinterDnD.Tk):  # type: ignore
        pass

else:
    DndApp = BaseApp


def parse_dnd_files(data: str) -> List[str]:
    s = data.strip()
    if not s:
        return []
    out = []
    buf = ""
    in_brace = False
    for ch in s:
        if ch == "{":
            in_brace = True
            buf = ""
        elif ch == "}":
            in_brace = False
            if buf:
                out.append(buf)
                buf = ""
        elif ch == " " and not in_brace:
            if buf:
                out.append(buf)
                buf = ""
        else:
            buf += ch
    if buf:
        out.append(buf)
    return out


DropMode = Literal["file", "dir"]


@dataclass
class DropBinding:
    entry: ttk.Entry
    set_value: Callable[[str], None]
    mode: DropMode = "file"


def normalize_dropped_path(raw: str, mode: DropMode) -> str:
    if mode == "file":
        return raw
    try:
        p = Path(raw)
        if p.exists() and p.is_file():
            return str(p.parent)
        return str(p)
    except Exception:
        return raw


def bind_path_drop(
    entry: ttk.Entry,
    set_value: Callable[[str], None],
    mode: DropMode = "file",
) -> None:
    if not DND_AVAILABLE:
        return

    def handler(event):
        files = parse_dnd_files(event.data)
        if not files:
            return event.action
        set_value(normalize_dropped_path(files[0], mode))
        return event.action

    entry.drop_target_register(DND_FILES)
    entry.dnd_bind("<<Drop>>", handler)


def bind_path_drops(bindings: Sequence[DropBinding]) -> None:
    if not DND_AVAILABLE:
        return
    for b in bindings:
        bind_path_drop(entry=b.entry, set_value=b.set_value, mode=b.mode)


def bind_file_drop(entry: ttk.Entry, set_value: Callable[[str], None]) -> None:
    bind_path_drop(entry=entry, set_value=set_value, mode="file")


def bind_dir_drop(entry: ttk.Entry, set_value: Callable[[str], None]) -> None:
    bind_path_drop(entry=entry, set_value=set_value, mode="dir")
