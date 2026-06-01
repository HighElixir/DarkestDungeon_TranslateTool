import tkinter as tk
from collections.abc import Callable, Mapping, Sequence
from tkinter import ttk


class PathHistoryManager:
    def __init__(self, initial: Mapping[str, Sequence[str]] | None = None, max_items: int = 10):
        self._max_items = max_items
        self._store: dict[str, list[str]] = {}
        if initial:
            for key, values in initial.items():
                clean = [str(v).strip() for v in values if str(v).strip()]
                if clean:
                    self._store[str(key)] = clean[: self._max_items]

    @classmethod
    def from_settings_value(
        cls,
        value: object,
        max_items: int = 10,
    ) -> "PathHistoryManager":
        if not isinstance(value, dict):
            return cls(max_items=max_items)
        initial: dict[str, list[str]] = {}
        for k, v in value.items():
            if isinstance(v, list):
                initial[str(k)] = [str(x) for x in v]
        return cls(initial=initial, max_items=max_items)

    def as_settings_value(self) -> dict[str, list[str]]:
        return {k: list(v) for k, v in self._store.items()}

    def values(self, key: str) -> list[str]:
        return list(self._store.get(key, []))

    def record(self, key: str, value: str) -> bool:
        p = value.strip()
        if not p:
            return False
        cur = [x for x in self._store.get(key, []) if x != p]
        cur.insert(0, p)
        self._store[key] = cur[: self._max_items]
        return True

    def set_var_and_record(self, key: str, var: tk.StringVar, value: str) -> bool:
        p = value.strip()
        if not p:
            return False
        var.set(p)
        return self.record(key, p)

    def refresh_comboboxes(self, mappings: Sequence[tuple[str, ttk.Combobox]]) -> None:
        for key, combo in mappings:
            combo.configure(values=self.values(key))

    def bind_combobox(
        self,
        key: str,
        combobox: ttk.Combobox,
        var: tk.StringVar,
        on_selected: Callable[[str], None] | None = None,
    ) -> None:
        def _handler(_event=None):
            v = combobox.get().strip()
            if not v:
                return
            if on_selected:
                on_selected(v)
            else:
                self.set_var_and_record(key, var, v)

        combobox.bind("<<ComboboxSelected>>", _handler)
