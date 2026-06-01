"""Autocomplete entry widget for the editor filter bar."""
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

# (token_start_index_in_text, replacement_text, display_text)
SuggestionResult = tuple[int, str, str]
SuggestionsProvider = Callable[[str, int], list[SuggestionResult]]

# The editor derives status via _derive_editor_status → same | different | blank_target | missing_source.
# missing_target rows are added for source entries absent from the target file (read-only).
_EDITOR_STATUS_VALUES = ["same", "skipped", "untranslated", "blank_target", "different", "missing_source", "missing_target"]


def build_editor_filter_suggestions(text: str, cursor: int) -> list[SuggestionResult]:
    """Return autocomplete suggestions for the editor filter entry.

    Recognises ``status:VALUE`` and ``-status:VALUE`` tokens and suggests
    completions as the user types.
    Valid editor statuses: same | untranslated | blank_target | different | missing_source | missing_target
    """
    before = text[:cursor]
    token_start = before.rfind(" ") + 1  # index right after the preceding space
    current_token = before[token_start:]

    neg = current_token.startswith("-")
    core = current_token[1:] if neg else current_token
    prefix = "-" if neg else ""
    low_core = core.lower()

    results: list[SuggestionResult] = []

    status_kw = "status:"
    if low_core and status_kw.startswith(low_core) and not low_core.startswith("status:"):
        # Partially typed e.g. "s", "st", "stat" → suggest "status:"
        repl = prefix + status_kw
        results.append((token_start, repl, repl))
    elif low_core.startswith("status:"):
        # Suggest matching status values, including comma-separated chains like
        # ``status:same,bl`` -> ``status:same,blank_target``.
        body = core[len("status:") :]
        parts = body.split(",")
        prior_parts = [str(p).strip().lower() for p in parts[:-1] if str(p).strip()]
        partial_val = str(parts[-1] if parts else "").strip().lower()
        prefix_parts = ",".join(prior_parts)
        for sv in _EDITOR_STATUS_VALUES:
            if sv.startswith(partial_val):
                status_body = f"{prefix_parts},{sv}" if prefix_parts else sv
                repl = prefix + "status:" + status_body
                results.append((token_start, repl, repl))

    return results


class AutocompleteEntry(ttk.Entry):
    """``ttk.Entry`` with a popup suggestion list driven by a provider callback."""

    def __init__(
        self,
        parent: tk.Widget,
        suggestions_provider: SuggestionsProvider,
        **kwargs,
    ) -> None:
        super().__init__(parent, **kwargs)
        self._provider = suggestions_provider
        self._popup: tk.Toplevel | None = None
        self._listbox: tk.Listbox | None = None
        self._current_suggestions: list[SuggestionResult] = []

        self.bind("<KeyRelease>", self._on_key_release)
        self.bind("<FocusIn>", lambda _e: self.after_idle(self._update_suggestions))
        self.bind("<ButtonRelease-1>", lambda _e: self.after_idle(self._update_suggestions))
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Escape>", lambda _e: self._hide())
        self.bind("<Down>", self._on_entry_down)
        self.bind("<Tab>", self._on_tab)

    # ------------------------------------------------------------------
    # Entry event handlers
    # ------------------------------------------------------------------

    def _on_key_release(self, event: tk.Event) -> None:
        if event.keysym in ("Escape", "Return", "KP_Enter", "Up", "Down", "Tab"):
            return
        self._update_suggestions()

    def _on_focus_out(self, _event: tk.Event) -> None:
        self.after(150, self._check_focus_and_hide)

    def _check_focus_and_hide(self) -> None:
        if self._popup and self._popup.winfo_exists():
            focused = self.focus_get()
            if focused is not self and focused is not self._listbox:
                self._hide()

    def _on_entry_down(self, _event: tk.Event) -> str | None:
        if self._listbox and self._popup and self._popup.winfo_exists():
            self._listbox.focus_set()
            if self._listbox.size() > 0:
                self._listbox.selection_clear(0, "end")
                self._listbox.selection_set(0)
                self._listbox.activate(0)
            return "break"
        return None

    def _on_tab(self, _event: tk.Event) -> str | None:
        if self._current_suggestions:
            self._apply_suggestion(0)
            return "break"
        return None

    # ------------------------------------------------------------------
    # Listbox event handlers
    # ------------------------------------------------------------------

    def _on_listbox_select(self, _event: tk.Event) -> None:
        if self._listbox is None:
            return
        sel = self._listbox.curselection()
        if sel:
            self._apply_suggestion(sel[0])

    def _on_listbox_key(self, event: tk.Event) -> str | None:
        if event.keysym in ("Return", "KP_Enter"):
            if self._listbox:
                sel = self._listbox.curselection()
                if sel:
                    self._apply_suggestion(sel[0])
            return "break"
        if event.keysym == "Escape":
            self._hide()
            self.focus_set()
            return "break"
        if event.keysym == "Up":
            if self._listbox:
                sel = self._listbox.curselection()
                if sel and sel[0] == 0:
                    self._hide()
                    self.focus_set()
                    return "break"
        return None

    # ------------------------------------------------------------------
    # Suggestion management
    # ------------------------------------------------------------------

    def _update_suggestions(self) -> None:
        text = self.get()
        cursor = self.index(tk.INSERT)
        suggestions = self._provider(text, cursor)
        self._current_suggestions = suggestions
        if suggestions:
            self._show(suggestions)
        else:
            self._hide()

    def _apply_suggestion(self, index: int) -> None:
        if index >= len(self._current_suggestions):
            return
        token_start, replacement, _ = self._current_suggestions[index]
        text = self.get()
        cursor = self.index(tk.INSERT)
        new_text = text[:token_start] + replacement + text[cursor:]
        self.delete(0, "end")
        self.insert(0, new_text)
        self.icursor(token_start + len(replacement))
        self._hide()
        self.focus_set()

    # ------------------------------------------------------------------
    # Popup management
    # ------------------------------------------------------------------

    def _show(self, suggestions: list[SuggestionResult]) -> None:
        height = min(6, len(suggestions))
        if self._popup is None or not self._popup.winfo_exists():
            self._popup = tk.Toplevel(self)
            self._popup.wm_overrideredirect(True)
            self._popup.wm_attributes("-topmost", True)
            frame = tk.Frame(self._popup, bd=1, relief="solid")
            frame.pack(fill="both", expand=True)
            self._listbox = tk.Listbox(
                frame,
                selectmode="single",
                activestyle="dotbox",
                height=height,
                exportselection=False,
            )
            self._listbox.pack(fill="both", expand=True)
            self._listbox.bind("<<ListboxSelect>>", self._on_listbox_select)
            self._listbox.bind("<KeyPress>", self._on_listbox_key)
        else:
            assert self._listbox is not None
            self._listbox.delete(0, "end")
            self._listbox.configure(height=height)

        for _, _, display in suggestions:
            self._listbox.insert("end", display)

        # Position popup flush below the entry widget
        self.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height()
        w = max(self.winfo_width(), 220)
        row_height = 20
        popup_h = height * row_height + 4
        self._popup.wm_geometry(f"{w}x{popup_h}+{x}+{y}")
        self._popup.deiconify()

    def _hide(self) -> None:
        self._current_suggestions = []
        if self._popup and self._popup.winfo_exists():
            self._popup.withdraw()
