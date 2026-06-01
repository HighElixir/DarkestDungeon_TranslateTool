
import json
import re
import shutil
import time
import urllib.parse
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from lxml import etree as LET

from ...core import best_text_score, filter_strings
from ...core.xml import find_language, iter_entries_with_id, load_tree, write_tree
from ...operations import insert_missing_target_entries
from ...translate_editor import (
    DEFAULT_GLOSSARY_FILE_NAME,
    MTProviderConfig,
    resolve_glossary_json_path,
    test_mt_provider_translation,
    upsert_glossary_term,
)
from ..autocomplete import AutocompleteEntry, build_editor_filter_suggestions
from ..validators import localize_validation_error, validate_localization_xml_dir

class EditorMixin:
    """Editor, memory, translate-editor, MT, and compare helper methods."""

    _EDITOR_FILTER_DEBOUNCE_MS = 180
    _EDITOR_TREEVIEW_HEAVY_ROWS = 4000

    def _load_memory_mod_folder(self):
        translated_mod_dir = self.var_mem_translated_mod_dir.get().strip()
        source_mod_dir = self.var_mem_source_mod_dir.get().strip()
        try:
            _, tgt_xmls = validate_localization_xml_dir(
                translated_mod_dir, self._t("translated_mod_dir", default="Translation Mod Folder")
            )
            _, src_xmls = validate_localization_xml_dir(
                source_mod_dir, self._t("source_mod_dir_2", default="Source Mod Folder")
            )
        except ValueError as e:
            self.var_mem_status.set(self._t("load_failed_status", default="Load failed:"))
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                localize_validation_error(e, self._t),
            )
            return

        tgt_names = {p.name for p in tgt_xmls}
        src_names = {p.name for p in src_xmls}
        common = sorted(tgt_names & src_names)
        if not common:
            self.var_mem_status.set(self._t("load_failed_status", default="Load failed:"))
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                self._t(
                    "memory_common_xml_not_found",
                    default="There is no XML common to source_mod and translated_mod.\nCheck each localization folder.",
                ),
            )
            return

        self._record_recent_path("memory_translated_mod", translated_mod_dir)
        self._record_recent_path("memory_source_mod", source_mod_dir)
        self._mem_xml_all = common
        self._apply_mem_xml_search()
        if not self.var_mem_xml_name.get().strip() and self._mem_xml_all:
            self.var_mem_xml_name.set(self._mem_xml_all[0])

        self.var_mem_status.set(
            self._t("memory_common_xml_count_status", default="OK: common XML {count}").format(
                count=len(self._mem_xml_all)
            )
        )
        self._log(f"[memory] folder load OK: common_xml={len(self._mem_xml_all)}\n")

    def _apply_mem_xml_search(self) -> None:
        needle = self.var_mem_xml_search.get().strip()
        if not self._mem_xml_all:
            self.cmb_mem_xml.configure(values=[])
            self.var_mem_xml_name.set("")
            return
        filtered = (
            filter_strings(self._mem_xml_all, needle, threshold=self._MEM_XML_FUZZY_THRESHOLD)
            if needle
            else list(self._mem_xml_all)
        )
        self.cmb_mem_xml.configure(values=filtered)
        if not filtered:
            self.var_mem_status.set(self._t("search_zero_results_status", default="0 search results"))
            self.var_mem_xml_name.set("")
            return
        if self.var_mem_xml_name.get().strip() not in filtered:
            self.var_mem_xml_name.set(filtered[0])

    def _sync_memory_output_ext(self):
        ext = ".tsv" if self.var_mem_format.get() == "tsv" else ".tmx"
        out = self.var_mem_out_file.get().strip()
        if not out:
            self.var_mem_out_file.set(f"translations{ext}")
            return
        p = Path(out)
        if p.suffix.lower() not in (".tsv", ".tmx"):
            self.var_mem_out_file.set(str(p.with_suffix(ext)))

    def _ensure_translate_editor_context(self) -> bool:
        if self._sync_translate_editor_selected_xml():
            return True
        messagebox.showerror(
            self._t("error_msg", default="Error"),
            self._t(
                "translate_editor_context_missing",
                default="translateEditor input is incomplete.\nAfter loading folders, select a common or individual XML, or specify the target/source XML paths directly.",
            ),
        )
        return False

    def _populate_compare_views(self, rows):
        if not hasattr(self, "tv_compare"):
            return
        self.tv_compare.delete(*self.tv_compare.get_children())
        show_file_always = bool(self.var_compare_show_file_always.get())
        id_occ_counts: dict[str, int] = {}
        for row in rows:
            if isinstance(row, dict):
                sid = str(row.get("sid", ""))
                occ = int(row.get("occurrence", 0))
            else:
                sid = str(getattr(row, "sid", ""))
                occ = int(getattr(row, "occurrence", 0))
            key = f"{sid}#{occ}"
            id_occ_counts[key] = id_occ_counts.get(key, 0) + 1

        for idx, row in enumerate(rows, start=1):
            file_name = row.get("file_name", "") if isinstance(row, dict) else ""
            sid = row.get("sid", "") if isinstance(row, dict) else str(getattr(row, "sid", ""))
            occ = int(row.get("occurrence", 0)) if isinstance(row, dict) else int(getattr(row, "occurrence", 0))
            source_text = row.get("source_text", "") if isinstance(row, dict) else str(getattr(row, "source_text", ""))
            target_text = row.get("target_text", "") if isinstance(row, dict) else str(getattr(row, "target_text", ""))
            status = row.get("status", "") if isinstance(row, dict) else str(getattr(row, "status", ""))

            sid_occ = f"{sid}#{occ}"
            if file_name and (show_file_always or id_occ_counts.get(sid_occ, 0) > 1):
                sid_occ = f"{file_name}:{sid_occ}"
            src_short = source_text.replace("\n", "\\n")
            tgt_short = target_text.replace("\n", "\\n")
            self.tv_compare.insert(
                "",
                "end",
                iid=f"c{idx}",
                values=(sid_occ, src_short, tgt_short, status),
            )

    def _filtered_compare_rows(self) -> list[object]:
        needle = self.var_compare_filter.get().strip().lower()
        if not needle:
            return list(self._compare_rows_all)

        out: list[object] = []
        for row in self._compare_rows_all:
            if isinstance(row, dict):
                file_name = str(row.get("file_name", ""))
                sid = str(row.get("sid", ""))
                occ = int(row.get("occurrence", 0))
                source_text = str(row.get("source_text", ""))
                target_text = str(row.get("target_text", ""))
                status = str(row.get("status", ""))
            else:
                file_name = ""
                sid = str(getattr(row, "sid", ""))
                occ = int(getattr(row, "occurrence", 0))
                source_text = str(getattr(row, "source_text", ""))
                target_text = str(getattr(row, "target_text", ""))
                status = str(getattr(row, "status", ""))

            sid_occ = f"{sid}#{occ}"
            if file_name:
                sid_occ = f"{file_name}:{sid_occ}"
            if (
                needle in sid_occ.lower()
                or needle in source_text.lower()
                or needle in target_text.lower()
                or needle in status.lower()
                or needle in file_name.lower()
            ):
                out.append(row)
        return out

    def _refresh_compare_preview(self) -> None:
        if not hasattr(self, "tv_compare"):
            return
        self._populate_compare_views(self._filtered_compare_rows())

    def _set_editor_source_preview(self, text: str) -> None:
        if not hasattr(self, "txt_editor_source"):
            return
        widget = self.txt_editor_source
        try:
            widget.configure(state="normal")
            cur = widget.get("1.0", "end-1c")
            if cur != text:
                widget.delete("1.0", "end")
                widget.insert("1.0", text)
            widget.configure(state="disabled")
        except Exception:
            pass

    def _copy_to_clipboard(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text or "")
        self.update_idletasks()

    def _copy_compare_field(self, field: str) -> None:
        iid = self._compare_context_iid or self.tv_compare.focus()
        if not iid:
            return
        values = self.tv_compare.item(iid, "values")
        if not values:
            return

        cols = [str(v) for v in values]
        idx_map = {"id": 0, "source": 1, "target": 2, "status": 3}
        if field == "row":
            self._copy_to_clipboard("\t".join(cols))
            return
        idx = idx_map.get(field)
        if idx is None or idx >= len(cols):
            return
        self._copy_to_clipboard(cols[idx])

    def _copy_compare_current_cell(self) -> None:
        iid = self._compare_context_iid or self.tv_compare.focus()
        col = self._compare_context_col or "#1"
        if not iid:
            return
        values = self.tv_compare.item(iid, "values")
        if not values:
            return
        try:
            col_idx = max(0, int(col.replace("#", "")) - 1)
        except Exception:
            col_idx = 0
        cols = [str(v) for v in values]
        if col_idx >= len(cols):
            return
        self._copy_to_clipboard(cols[col_idx])

    def _on_compare_right_click(self, event) -> None:
        iid = self.tv_compare.identify_row(event.y)
        col = self.tv_compare.identify_column(event.x) or "#1"
        if iid:
            self.tv_compare.selection_set(iid)
            self.tv_compare.focus(iid)
            self._compare_context_iid = iid
            self._compare_context_col = col
        try:
            self.compare_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.compare_menu.grab_release()

    def _on_compare_double_click(self, event) -> None:
        iid = self.tv_compare.identify_row(event.y)
        col = self.tv_compare.identify_column(event.x) or "#1"
        if not iid:
            return
        self._compare_context_iid = iid
        self._compare_context_col = col
        self._copy_compare_current_cell()

    def _on_compare_ctrl_c(self, _event=None):
        iid = self.tv_compare.focus()
        if not iid:
            return "break"
        self._compare_context_iid = iid
        self._copy_compare_current_cell()
        return "break"

    def _editor_copy_selected_rows_tsv(self) -> None:
        """Ctrl+Shift+C: copy all selected Treeview rows as TSV (id, target)."""
        sel = self.tv_editor.selection()
        if not sel:
            iid = self.tv_editor.focus()
            sel = (iid,) if iid else ()
        lines = []
        for iid in sel:
            values = self.tv_editor.item(iid, "values")
            if values and len(values) >= 4:
                lines.append(f"{values[1]}\t{values[3]}")  # id#occ \t target
        if lines:
            self._copy_to_clipboard("\n".join(lines))

    def _editor_import_tsv_from_clipboard(self) -> None:
        """Ctrl+Shift+V: paste TSV (id[#occ]\ttarget) from clipboard and apply to matching rows."""
        try:
            raw = self.clipboard_get()
        except Exception:
            return
        if not raw.strip():
            return

        # Parse TSV: each line "id#occ<TAB>text" or "id<TAB>text"
        updates: dict[str, str] = {}
        skipped = 0
        for line in raw.splitlines():
            parts = line.split("\t", 1)
            if len(parts) != 2:
                skipped += 1
                continue
            id_part, text = parts[0].strip(), parts[1]
            updates[id_part] = text

        if not updates:
            messagebox.showinfo(self._t("info_msg", default="Info"), self._t("row", default="There were no rows available to import."))
            return

        # Match against loaded rows: key format is "xml_path::sid::occ"
        # id_part may be "sid#occ" or "sid" (matches occ=1 or all)
        matched = 0
        self._push_editor_undo_group_start()
        for row in self._editor_rows_all:
            key = str(row.get("key", ""))
            if key.startswith("missing::"):
                continue
            sid = str(row.get("sid", ""))
            occ = int(row.get("occurrence", 1))
            sid_occ = f"{sid}#{occ}"
            if sid_occ in updates:
                new_text = updates[sid_occ]
            elif sid in updates and occ == 1:
                new_text = updates[sid]
            else:
                continue
            if self._apply_editor_value(key, new_text):
                matched += 1
        self._close_editor_undo_group(matched)

        self._refresh_editor_preview()
        msg = self._t("applied_rows_count_msg", default="Applied {count} rows.").format(
            count=matched
        )
        if skipped:
            msg += "\n" + self._t(
                "format_error_skip_count_msg",
                default="Skipped {count} rows due to format errors.",
            ).format(count=skipped)
        messagebox.showinfo(self._t("tsv_2", default="Import TSV"), msg)

    def _copy_editor_field(self, field: str) -> None:
        iid = self._editor_context_iid or self.tv_editor.focus()
        if not iid:
            return
        values = self.tv_editor.item(iid, "values")
        if not values:
            return

        cols = [str(v) for v in values]
        idx_map = {
            "file": 0,
            "id": 1,
            "source": 2,
            "target": 3,
            "status": 4,
            "dirty": 5,
        }
        if field == "row":
            self._copy_to_clipboard("\t".join(cols))
            return
        idx = idx_map.get(field)
        if idx is None or idx >= len(cols):
            return
        self._copy_to_clipboard(cols[idx])

    def _copy_editor_current_cell(self) -> None:
        iid = self._editor_context_iid or self.tv_editor.focus()
        col = self._editor_context_col or "#1"
        if not iid:
            return
        values = self.tv_editor.item(iid, "values")
        if not values:
            return
        try:
            col_idx = max(0, int(col.replace("#", "")) - 1)
        except Exception:
            col_idx = 0
        cols = [str(v) for v in values]
        if col_idx >= len(cols):
            return
        self._copy_to_clipboard(cols[col_idx])

    def _editor_get_selected_text(self, widget) -> str:
        """Return the currently selected text in *widget*, or empty string."""
        try:
            return widget.get("sel.first", "sel.last")
        except Exception:
            return ""

    def _editor_search_with_selection(self, widget) -> None:
        """Set the filter bar to the selected text in *widget*."""
        sel = self._editor_get_selected_text(widget).strip()
        if not sel:
            return
        self.var_editor_filter.set(sel)
        if hasattr(self, "ent_editor_filter"):
            self.ent_editor_filter.focus_set()

    def _editor_search_prefill_widget(self, event=None):
        widget = getattr(event, "widget", None)
        if widget is None:
            try:
                widget = self.focus_get()
            except Exception:
                widget = None
        if widget in (getattr(self, "txt_editor_source", None), getattr(self, "txt_editor_body", None)):
            return widget
        return None

    @staticmethod
    def _set_editor_search_entry_invalid(entry, invalid: bool) -> None:
        color = "#cc3333" if invalid else "#a0a0a0"
        fill = "#fff1f1" if invalid else "#ffffff"
        try:
            entry.configure(highlightbackground=color, highlightcolor=color, highlightthickness=2 if invalid else 1)
            entry.configure(bg=fill)
        except Exception:
            pass

    @staticmethod
    def _expand_editor_regex_replace(
        match: re.Match[str],
        replace_template: str,
        *,
        source_text: str,
        target_text: str,
    ) -> str:
        expanded = match.expand(replace_template)
        return expanded.replace("${source}", source_text).replace("${target}", target_text)

    @classmethod
    def _apply_editor_regex_replace_all(
        cls,
        pattern: re.Pattern[str],
        text: str,
        replace_template: str,
        *,
        source_text: str,
        allow_zero_width: bool = False,
    ) -> str:
        def repl(match: re.Match[str]) -> str:
            if match.end() == match.start() and not allow_zero_width:
                return match.group(0)
            return cls._expand_editor_regex_replace(
                match,
                replace_template,
                source_text=source_text,
                target_text=text,
            )

        return pattern.sub(repl, text)

    @staticmethod
    def _expand_editor_regex_search_tokens(pattern_text: str) -> str:
        return str(pattern_text).replace("${blank}", r"\A\s*\Z")

    @staticmethod
    def _editor_regex_allows_zero_width_matches(pattern_text: str) -> bool:
        return "${blank}" in str(pattern_text)

    def _schedule_editor_search_preview_refresh(
        self,
        dialog: tk.Toplevel,
        state: dict[str, object],
        invalidate_matches,
        build_matches,
    ) -> None:
        invalidate_matches()
        job = state.get("preview_job")
        if job is not None:
            try:
                dialog.after_cancel(job)
            except Exception:
                pass
        state["preview_job"] = dialog.after(
            self._EDITOR_FILTER_DEBOUNCE_MS,
            lambda: build_matches(notify_empty=False),
        )

    def _editor_bulk_replace_in_targets(self, find_widget=None, *, focus_replace: bool = False) -> None:
        """Open a lightweight VS-like search/replace dialog for target text."""
        pre_find = ""
        if find_widget is not None:
            pre_find = self._editor_get_selected_text(find_widget).strip()

        existing = getattr(self, "_editor_search_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    if pre_find and hasattr(self, "_editor_search_find_var"):
                        self._editor_search_find_var.set(pre_find)
                    existing.deiconify()
                    existing.lift()
                    target = (
                        getattr(self, "_editor_search_replace_entry", None)
                        if focus_replace
                        else getattr(self, "_editor_search_find_entry", None)
                    )
                    if target is not None:
                        target.focus_set()
                        target.selection_range(0, "end")
                    return
            except Exception:
                pass

        dlg = tk.Toplevel(self)
        self._editor_search_dialog = dlg
        dlg.title(self._t("editor_search_dialog_title", default="検索 / 置換"))
        dlg.resizable(False, False)
        dlg.transient(self)

        pad = 8
        ttk.Label(dlg, text=self._t("search", default="Search Text:")).grid(row=0, column=0, sticky="w", padx=pad, pady=(pad, 2))
        var_find = tk.StringVar(value=pre_find)
        self._editor_search_find_var = var_find
        ent_find = tk.Entry(dlg, textvariable=var_find, width=40, relief="solid", bd=1, highlightthickness=1)
        self._editor_search_find_entry = ent_find
        ent_find.grid(row=0, column=1, sticky="ew", padx=pad, pady=(pad, 2))
        self._set_editor_search_entry_invalid(ent_find, False)

        ttk.Label(dlg, text=self._t("after_replace", default="After Replace:")).grid(row=1, column=0, sticky="w", padx=pad, pady=(2, 2))
        var_replace = tk.StringVar()
        self._editor_search_replace_var = var_replace
        ent_replace = tk.Entry(dlg, textvariable=var_replace, width=40, relief="solid", bd=1, highlightthickness=1)
        self._editor_search_replace_entry = ent_replace
        ent_replace.grid(row=1, column=1, sticky="ew", padx=pad, pady=(2, 2))

        var_scope = tk.StringVar(value="filtered")
        ttk.Label(dlg, text=self._t("target_2", default="Target:")).grid(row=2, column=0, sticky="w", padx=pad, pady=(2, 2))
        scope_frame = ttk.Frame(dlg)
        scope_frame.grid(row=2, column=1, sticky="w", padx=pad, pady=(2, 2))
        ttk.Radiobutton(scope_frame, text=self._t("filter_row", default="Filtered Rows Only"), variable=var_scope, value="filtered").pack(side="left")
        ttk.Radiobutton(scope_frame, text=self._t("all_rows", default="All Rows"), variable=var_scope, value="all").pack(side="left", padx=(8, 0))

        var_case = tk.BooleanVar(value=False)
        ttk.Checkbutton(dlg, text=self._t("ignore_case_2", default="Case-insensitive"), variable=var_case).grid(
            row=3, column=0, columnspan=2, sticky="w", padx=pad, pady=(2, 2)
        )

        var_regex = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            dlg,
            text=self._t("regex_mode_1", default=r"Regex Mode (supports \1, ${source}, ${target}, ${blank})"),
            variable=var_regex,
        ).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=pad, pady=(2, 2)
        )

        var_result = tk.StringVar(value="")
        ttk.Label(dlg, textvariable=var_result, foreground="gray").grid(
            row=5, column=0, columnspan=2, sticky="w", padx=pad, pady=(2, 2)
        )

        state: dict[str, object] = {"matches": [], "index": -1, "preview_job": None}

        def current_search_signature() -> tuple[str, bool, bool, str]:
            return (
                str(var_find.get()),
                bool(var_case.get()),
                bool(var_regex.get()),
                str(var_scope.get()),
            )

        def allow_zero_width_matches() -> bool:
            return bool(var_regex.get()) and self._editor_regex_allows_zero_width_matches(var_find.get())

        def invalidate_matches(*_args) -> None:
            state["matches"] = []
            state["index"] = -1
            state["query_sig"] = None
            var_result.set("")

        def compile_pattern(*, notify_empty: bool = True):
            find = var_find.get()
            if not find:
                self._set_editor_search_entry_invalid(ent_find, False)
                if notify_empty:
                    messagebox.showwarning(
                        self._t("ui_msg_225", default="Warning"),
                        self._t("search_text_required", default="Enter a search string."),
                        parent=dlg,
                    )
                return None
            flags = re.IGNORECASE if var_case.get() else 0
            if var_regex.get():
                try:
                    pattern = re.compile(self._expand_editor_regex_search_tokens(find), flags)
                    self._set_editor_search_entry_invalid(ent_find, False)
                    return pattern
                except re.error as exc:
                    self._set_editor_search_entry_invalid(ent_find, True)
                    var_result.set(
                        f"{self._t('ui_msg_226', default='Regex Error')}: {exc}"
                    )
                    return None
            self._set_editor_search_entry_invalid(ent_find, False)
            return re.compile(re.escape(find), flags)

        def search_rows():
            return self._filtered_editor_rows() if var_scope.get() == "filtered" else list(self._editor_rows_all)

        def build_matches(*, notify_empty: bool = True):
            pattern = compile_pattern(notify_empty=notify_empty)
            if pattern is None:
                return None
            matches: list[tuple[str, int, int]] = []
            for row in search_rows():
                key = str(row.get("key", ""))
                if key.startswith("missing::"):
                    continue
                text = str(row.get("text", ""))
                for m in pattern.finditer(text):
                    if m.end() > m.start() or allow_zero_width_matches():
                        matches.append((key, m.start(), m.end()))
            state["matches"] = matches
            state["index"] = -1
            state["query_sig"] = current_search_signature()
            var_result.set(
                self._t("editor_search_matches_msg", default="{count} matches").format(count=len(matches))
                if matches
                else self._t("editor_search_no_matches", default="No matches")
            )
            return pattern

        def show_match(match_index: int) -> bool:
            matches = list(state.get("matches", []))
            if not matches:
                var_result.set(self._t("editor_search_no_matches", default="No matches"))
                return False
            match_index %= len(matches)
            state["index"] = match_index
            key, start_off, end_off = matches[match_index]
            self._focus_editor_row_by_key(str(key))
            self._sync_editor_text_from_selected()
            if hasattr(self, "txt_editor_body"):
                start = f"1.0+{int(start_off)}c"
                end = f"1.0+{int(end_off)}c"
                try:
                    self.txt_editor_body.focus_set()
                    self.txt_editor_body.tag_remove("sel", "1.0", "end")
                    self.txt_editor_body.tag_add("sel", start, end)
                    self.txt_editor_body.mark_set("insert", end)
                    self.txt_editor_body.see(start)
                except Exception:
                    pass
            var_result.set(
                self._t("editor_search_match_pos_msg", default="Match {current}/{total}").format(
                    current=match_index + 1,
                    total=len(matches),
                )
            )
            return True

        def do_find_next(step: int = 1):
            matches = list(state.get("matches", []))
            if state.get("query_sig") != current_search_signature() or not matches:
                if build_matches() is None:
                    return
                matches = list(state.get("matches", []))
            if not matches:
                return
            cur = int(state.get("index", -1))
            next_index = 0 if cur < 0 else cur + step
            show_match(next_index)

        def do_replace_current():
            if state.get("query_sig") != current_search_signature() or not list(state.get("matches", [])):
                if build_matches() is None:
                    return
                if not show_match(0):
                    return
            matches = list(state.get("matches", []))
            idx = int(state.get("index", -1))
            if idx < 0 or idx >= len(matches):
                return
            key, start_off, end_off = matches[idx]
            row = self._get_editor_row_by_key(str(key))
            if row is None:
                return
            text = str(row.get("text", ""))
            pattern = compile_pattern()
            if pattern is None:
                return
            if var_regex.get():
                match = pattern.search(text, int(start_off))
                if match is None or match.start() != int(start_off) or match.end() != int(end_off):
                    return
                if match.end() == match.start() and not allow_zero_width_matches():
                    return
                replacement = self._expand_editor_regex_replace(
                    match,
                    var_replace.get(),
                    source_text=str(row.get("source_text", "")),
                    target_text=text,
                )
            else:
                replacement = var_replace.get()
            new_text = text[: int(start_off)] + replacement + text[int(end_off) :]
            self._apply_editor_value(str(key), new_text, record_history=True, clear_redo=True)
            self._refresh_editor_preview()
            self._focus_editor_row_by_key(str(key))
            self._sync_editor_text_from_selected()
            build_matches()
            do_find_next(1)

        def do_replace():
            pattern = compile_pattern()
            if pattern is None:
                return
            replace = var_replace.get()
            target_rows = search_rows()
            self._push_editor_undo_group_start()
            count = 0
            for row in target_rows:
                key = str(row.get("key", ""))
                if key.startswith("missing::"):
                    continue
                text = str(row.get("text", ""))
                if not pattern.search(text):
                    continue
                if var_regex.get():
                    source_text = str(row.get("source_text", ""))
                    new_text = self._apply_editor_regex_replace_all(
                        pattern,
                        text,
                        replace,
                        source_text=source_text,
                        allow_zero_width=allow_zero_width_matches(),
                    )
                else:
                    new_text = pattern.sub(replace, text)
                if new_text != text:
                    self._apply_editor_value(key, new_text, record_history=True, clear_redo=False)
                    count += 1
            self._close_editor_undo_group(count)
            self._refresh_editor_preview()
            build_matches()
            var_result.set(
                self._t("replaced_rows_count_msg", default="Replaced {count} rows.").format(count=count)
            )
            self._log(
                f"[editor] bulk_replace: find={var_find.get()!r} replace={replace!r} regex={var_regex.get()} count={count}\n"
            )

        def close_dialog():
            job = state.get("preview_job")
            if job is not None:
                try:
                    dlg.after_cancel(job)
                except Exception:
                    pass
            for attr in (
                "_editor_search_dialog",
                "_editor_search_find_var",
                "_editor_search_find_entry",
                "_editor_search_replace_var",
                "_editor_search_replace_entry",
            ):
                setattr(self, attr, None)
            dlg.destroy()

        def focus_find_entry():
            ent_find.focus_set()
            ent_find.selection_range(0, "end")
            return "break"

        def focus_replace_entry():
            ent_replace.focus_set()
            ent_replace.selection_range(0, "end")
            return "break"

        btn_frame = ttk.Frame(dlg)
        btn_frame.grid(row=6, column=0, columnspan=2, pady=(4, pad))
        ttk.Button(btn_frame, text=self._t("editor_search_prev", default="前へ"), command=lambda: do_find_next(-1)).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=self._t("editor_search_next", default="次へ"), command=lambda: do_find_next(1)).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=self._t("editor_search_replace_one", default="置換"), command=do_replace_current).pack(side="left", padx=4)
        ttk.Button(
            btn_frame,
            text=self._t("editor_search_replace_all", default="すべて置換"),
            command=do_replace,
        ).pack(side="left", padx=4)
        ttk.Button(btn_frame, text=self._t("close_button", default="Close"), command=close_dialog).pack(side="left", padx=4)

        dlg.columnconfigure(1, weight=1)
        var_find.trace_add(
            "write",
            lambda *_: self._schedule_editor_search_preview_refresh(dlg, state, invalidate_matches, build_matches),
        )
        var_scope.trace_add(
            "write",
            lambda *_: self._schedule_editor_search_preview_refresh(dlg, state, invalidate_matches, build_matches),
        )
        var_case.trace_add(
            "write",
            lambda *_: self._schedule_editor_search_preview_refresh(dlg, state, invalidate_matches, build_matches),
        )
        var_regex.trace_add(
            "write",
            lambda *_: self._schedule_editor_search_preview_refresh(dlg, state, invalidate_matches, build_matches),
        )
        ent_find.bind("<Return>", lambda _e: (do_find_next(1), "break")[1])
        ent_find.bind("<Shift-Return>", lambda _e: (do_find_next(-1), "break")[1])
        ent_replace.bind("<Return>", lambda _e: (do_replace_current(), "break")[1])
        dlg.bind("<Control-f>", lambda _e: focus_find_entry())
        dlg.bind("<Control-F>", lambda _e: focus_find_entry())
        dlg.bind("<Control-h>", lambda _e: focus_replace_entry())
        dlg.bind("<Control-H>", lambda _e: focus_replace_entry())
        dlg.bind("<F3>", lambda _e: (do_find_next(1), "break")[1])
        dlg.bind("<Shift-F3>", lambda _e: (do_find_next(-1), "break")[1])
        dlg.bind("<Escape>", lambda _e: (close_dialog(), "break")[1])
        dlg.protocol("WM_DELETE_WINDOW", close_dialog)
        if focus_replace:
            ent_replace.focus_set()
        else:
            ent_find.focus_set()
        if pre_find:
            ent_find.select_range(0, "end")

    # ------------------------------------------------------------------
    # Snippet methods
    # ------------------------------------------------------------------

    def _open_snippet_popup(self, event=None) -> str:
        """Open a popup to pick a snippet and insert it into txt_editor_body."""
        snippets = getattr(self, "_editor_snippets", [])
        if not snippets:
            messagebox.showinfo(
                self._t("ui_msg_227", default="Snippet"),
                self._t(
                    "snippet_not_registered_msg",
                    default="No snippets are registered.\nAdd one from the right-click menu -> Snippet Manager.",
                ),
            )
            return "break"

        popup = tk.Toplevel(self)
        popup.title(self._t("ui_msg_223", default="Insert Snippet"))
        popup.resizable(False, False)
        popup.grab_set()
        popup.transient(self)

        lb = tk.Listbox(popup, width=50, height=min(len(snippets), 12), selectmode="single")
        lb.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        sb = ttk.Scrollbar(popup, orient="vertical", command=lb.yview)
        sb.pack(side="left", fill="y", pady=4)
        lb.configure(yscrollcommand=sb.set)

        for s in snippets:
            lb.insert("end", s["label"])

        def do_insert(evt=None):
            sel = lb.curselection()
            if not sel:
                return
            text = snippets[sel[0]]["text"]
            try:
                self.txt_editor_body.insert(tk.INSERT, text)
            except Exception:
                pass
            popup.destroy()

        lb.bind("<Return>", do_insert)
        lb.bind("<Double-Button-1>", do_insert)
        ttk.Button(popup, text=self._t("ui_msg_211", default="Insert"), command=do_insert).pack(pady=(0, 4))
        if lb.size():
            lb.selection_set(0)
            lb.activate(0)
        lb.focus_set()
        return "break"

    def _open_snippet_manager(self) -> None:
        """CRUD dialog for managing snippets."""
        snippets: list[dict[str, str]] = getattr(self, "_editor_snippets", [])
        if not hasattr(self, "_editor_snippets"):
            self._editor_snippets = snippets

        dlg = tk.Toplevel(self)
        dlg.title(self._t("ui_msg_224", default="Snippet Manager"))
        dlg.resizable(True, True)
        dlg.grab_set()
        dlg.transient(self)

        pad = 6
        frame_list = ttk.Frame(dlg)
        frame_list.pack(side="left", fill="both", expand=True, padx=pad, pady=pad)

        lb = tk.Listbox(frame_list, width=30, height=12, selectmode="single")
        lb.pack(side="left", fill="both", expand=True)
        sb_lb = ttk.Scrollbar(frame_list, orient="vertical", command=lb.yview)
        sb_lb.pack(side="left", fill="y")
        lb.configure(yscrollcommand=sb_lb.set)

        frame_edit = ttk.Frame(dlg)
        frame_edit.pack(side="left", fill="both", expand=True, padx=pad, pady=pad)

        ttk.Label(frame_edit, text=self._t("label", default="Label:")).grid(row=0, column=0, sticky="w")
        var_label = tk.StringVar()
        ent_label = ttk.Entry(frame_edit, textvariable=var_label, width=30)
        ent_label.grid(row=0, column=1, sticky="ew", pady=(0, 4))

        ttk.Label(frame_edit, text=self._t("body", default="Body:")).grid(row=1, column=0, sticky="nw")
        txt_body = tk.Text(frame_edit, width=30, height=6, wrap="word")
        txt_body.grid(row=1, column=1, sticky="nsew", pady=(0, 4))
        frame_edit.rowconfigure(1, weight=1)
        frame_edit.columnconfigure(1, weight=1)

        def _refresh_lb():
            lb.delete(0, "end")
            for s in self._editor_snippets:
                lb.insert("end", s["label"])

        def _on_select(evt=None):
            sel = lb.curselection()
            if not sel:
                return
            s = self._editor_snippets[sel[0]]
            var_label.set(s["label"])
            txt_body.delete("1.0", "end")
            txt_body.insert("1.0", s["text"])

        lb.bind("<<ListboxSelect>>", _on_select)
        _refresh_lb()

        def _add():
            label = var_label.get().strip()
            text = txt_body.get("1.0", "end-1c")
            if not label:
                messagebox.showwarning(self._t("ui_msg_225", default="Warning"), self._t("snippet_label_input_required", default="Enter a label."), parent=dlg)
                return
            self._editor_snippets.append({"label": label, "text": text})
            _refresh_lb()
            self._save_settings()

        def _update():
            sel = lb.curselection()
            if not sel:
                messagebox.showwarning(self._t("ui_msg_225", default="Warning"), self._t("snippet_select_item_to_update", default="Select an item to update."), parent=dlg)
                return
            label = var_label.get().strip()
            text = txt_body.get("1.0", "end-1c")
            if not label:
                messagebox.showwarning(self._t("ui_msg_225", default="Warning"), self._t("snippet_label_input_required", default="Enter a label."), parent=dlg)
                return
            self._editor_snippets[sel[0]] = {"label": label, "text": text}
            _refresh_lb()
            lb.selection_set(sel[0])
            self._save_settings()

        def _delete():
            sel = lb.curselection()
            if not sel:
                messagebox.showwarning(self._t("ui_msg_225", default="Warning"), self._t("snippet_select_item_to_delete", default="Select an item to delete."), parent=dlg)
                return
            if not messagebox.askyesno(self._t("confirm_msg", default="Confirm"), self._t("snippet_delete_confirm", default='Delete "{label}"?').format(label=self._editor_snippets[sel[0]]["label"]), parent=dlg):
                return
            del self._editor_snippets[sel[0]]
            _refresh_lb()
            self._save_settings()

        def _move_up():
            sel = lb.curselection()
            if not sel or sel[0] == 0:
                return
            i = sel[0]
            self._editor_snippets[i - 1], self._editor_snippets[i] = self._editor_snippets[i], self._editor_snippets[i - 1]
            _refresh_lb()
            lb.selection_set(i - 1)
            self._save_settings()

        def _move_down():
            sel = lb.curselection()
            if not sel or sel[0] >= len(self._editor_snippets) - 1:
                return
            i = sel[0]
            self._editor_snippets[i], self._editor_snippets[i + 1] = self._editor_snippets[i + 1], self._editor_snippets[i]
            _refresh_lb()
            lb.selection_set(i + 1)
            self._save_settings()

        btn_row = ttk.Frame(frame_edit)
        btn_row.grid(row=2, column=0, columnspan=2, pady=(4, 0), sticky="w")
        ttk.Button(btn_row, text=self._t("add", default="Add"), command=_add).pack(side="left", padx=2)
        ttk.Button(btn_row, text=self._t("update", default="Update"), command=_update).pack(side="left", padx=2)
        ttk.Button(btn_row, text=self._t("delete", default="Delete"), command=_delete).pack(side="left", padx=2)
        ttk.Button(btn_row, text=self._t("ui_msg_217", default="↑"), command=_move_up).pack(side="left", padx=2)
        ttk.Button(btn_row, text=self._t("ui_msg_218", default="↓"), command=_move_down).pack(side="left", padx=2)
        ttk.Button(btn_row, text=self._t("close_button", default="Close"), command=dlg.destroy).pack(side="left", padx=(8, 2))

    # ------------------------------------------------------------------
    # Skip-translation sidecar (one translate_skip.json per mod) helpers
    # ------------------------------------------------------------------

    def _skip_mod_path(self) -> "Path":
        mod_dir = self.var_translated_mod_dir.get().strip()
        if not mod_dir:
            return Path.cwd() / "translate_skip.json"
        return Path(mod_dir) / "translate_skip.json"

    def _load_skip_mod(self) -> None:
        """Load translate_skip.json for the current mod into _editor_skip_data."""
        p = self._skip_mod_path()
        self._editor_skip_data = {"sids": {}, "texts": set()}
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                raw_sids = data.get("sids", {})
                if isinstance(raw_sids, dict):
                    self._editor_skip_data["sids"] = {k: set(v) for k, v in raw_sids.items()}
                self._editor_skip_data["texts"] = set(data.get("texts", []))
            except Exception:
                pass

    def _save_skip_mod(self) -> None:
        """Persist _editor_skip_data to translate_skip.json in the mod folder."""
        p = self._skip_mod_path()
        sids_out = {k: sorted(v) for k, v in self._editor_skip_data.get("sids", {}).items() if v}
        texts_out = sorted(self._editor_skip_data.get("texts", set()))
        if sids_out or texts_out:
            p.write_text(
                json.dumps({"sids": sids_out, "texts": texts_out}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        elif p.exists():
            p.unlink()

    def _is_skip_marked(self, xml_path: str, sid: str, source_text: str) -> bool:
        sids_map = self._editor_skip_data.get("sids", {})
        if sid in sids_map.get(xml_path, set()):
            return True
        return source_text in self._editor_skip_data.get("texts", set())

    def _mark_skip_translation(self, scope: str = "sid") -> None:
        """scope: 'sid' = this SID only, 'text' = same source text across all XMLs."""
        key = ""
        if self._editor_context_iid:
            key = self._editor_iid_to_key.get(self._editor_context_iid, "")
        if not key:
            key = self._get_editor_selected_key() or self._editor_selected_key
        if not key or key.startswith("missing::"):
            messagebox.showwarning(self._t("ui_msg_225", default="Warning"), self._t("row_select_run", default="Select a row before running!"))
            return
        row = self._get_editor_row_by_key(key)
        if row is None:
            return
        xml_path = str(row.get("xml_path", ""))
        sid = str(row.get("sid", ""))
        source_text = str(row.get("source_text", ""))
        if scope == "sid":
            self._editor_skip_data.setdefault("sids", {}).setdefault(xml_path, set()).add(sid)
        else:
            self._editor_skip_data.setdefault("texts", set()).add(source_text)
        self._save_skip_mod()
        # Recompute status for affected rows
        for r in self._editor_rows_all:
            r_xml = str(r.get("xml_path", ""))
            r_sid = str(r.get("sid", ""))
            r_src = str(r.get("source_text", ""))
            affected = (scope == "sid" and r_xml == xml_path and r_sid == sid) or \
                       (scope == "text" and r_src == source_text)
            if affected and r.get("status") == "untranslated":
                r["status"] = "skipped"
        self._refresh_editor_preview()
        self._log(f"[editor] skip_translation: scope={scope} sid={sid!r}\n")

    def _unmark_skip_translation(self) -> None:
        key = ""
        if self._editor_context_iid:
            key = self._editor_iid_to_key.get(self._editor_context_iid, "")
        if not key:
            key = self._get_editor_selected_key() or self._editor_selected_key
        if not key or key.startswith("missing::"):
            messagebox.showwarning(self._t("ui_msg_225", default="Warning"), self._t("row_select_run", default="Select a row before running!"))
            return
        row = self._get_editor_row_by_key(key)
        if row is None:
            return
        xml_path = str(row.get("xml_path", ""))
        sid = str(row.get("sid", ""))
        source_text = str(row.get("source_text", ""))
        sids_map = self._editor_skip_data.get("sids", {})
        sids_map.get(xml_path, set()).discard(sid)
        self._editor_skip_data.get("texts", set()).discard(source_text)
        self._save_skip_mod()
        # Recompute status for affected rows
        for r in self._editor_rows_all:
            r_xml = str(r.get("xml_path", ""))
            r_sid = str(r.get("sid", ""))
            r_src = str(r.get("source_text", ""))
            if r.get("status") == "skipped" and (r_xml == xml_path and r_sid == sid or r_src == source_text):
                r["status"] = self._derive_editor_status(r_src, str(r.get("text", "")))
        self._refresh_editor_preview()

    def _add_editor_row_term_to_mod_rules(self) -> None:
        mod_dir = self.var_translated_mod_dir.get().strip()
        if not mod_dir:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("translated_mod_dir_set_first", default="Load the translation mod folder first!"))
            return

        key = ""
        if self._editor_context_iid:
            key = self._editor_iid_to_key.get(self._editor_context_iid, "")
        if not key:
            key = self._get_editor_selected_key() or self._editor_selected_key
        if not key:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("row_select_run", default="Select a row before running!"))
            return

        row = self._get_editor_row_by_key(key)
        if row is None:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("selected_row", default="Could not retrieve information for the selected row."))
            return

        source_text = str(row.get("source_text", "")).strip()
        target_text = str(row.get("text", "")).strip()
        if not source_text:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_row_term_add", default="Rows with an empty source cannot be added as terms."))
            return

        p = resolve_glossary_json_path(mod_dir, DEFAULT_GLOSSARY_FILE_NAME)
        created, resolved = upsert_glossary_term(
            path=p,
            source_text=source_text,
            target_text=target_text,
            ignore_case=False,
        )
        self.var_rules_file.set(resolved)
        self._record_recent_path("rules_file", resolved)
        self._refresh_term_hits()
        self._log(
            f"[terms] {'added' if created else 'updated'} from editor: "
            f"{source_text} => {target_text}\n"
        )

    def _add_editor_row_term_to_generic_rules(self) -> None:
        key = ""
        if self._editor_context_iid:
            key = self._editor_iid_to_key.get(self._editor_context_iid, "")
        if not key:
            key = self._get_editor_selected_key() or self._editor_selected_key
        if not key:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("row_select_run", default="Select a row before running!"))
            return

        row = self._get_editor_row_by_key(key)
        if row is None:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("selected_row", default="Could not retrieve information for the selected row."))
            return

        source_text = str(row.get("source_text", "")).strip()
        target_text = str(row.get("text", "")).strip()
        if not source_text:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_row_term_add", default="Rows with an empty source cannot be added as terms."))
            return

        p = self._resolve_generic_rules_file_path()
        if not p:
            return
        created, resolved = upsert_glossary_term(
            path=p,
            source_text=source_text,
            target_text=target_text,
            ignore_case=False,
        )
        self.var_rules_file.set(resolved)
        self._record_recent_path("rules_file", resolved)
        self._refresh_term_hits()
        self._log(
            f"[rules-generic] {'added' if created else 'updated'} from editor: "
            f"{source_text} => {target_text}\n"
        )

    def _on_editor_right_click(self, event) -> str:
        iid = self.tv_editor.identify_row(event.y)
        col = self.tv_editor.identify_column(event.x) or "#1"
        if iid:
            self.tv_editor.selection_set(iid)
            self.tv_editor.focus(iid)
            self._editor_context_iid = iid
            self._editor_context_col = col
        try:
            self.editor_list_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.editor_list_menu.grab_release()
        return "break"

    def _on_editor_ctrl_c(self, _event=None):
        iid = self.tv_editor.focus()
        if not iid:
            return "break"
        self._editor_context_iid = iid
        self._copy_editor_current_cell()
        return "break"

    def _resolve_editor_target_xml_paths(self) -> list[Path]:
        translated_mod = self.var_translated_mod_dir.get().strip()
        names: list[str] = []
        if self._te_use_all_xml() and self._te_target_xml_all:
            names = list(self._te_target_xml_all)
        elif self.var_te_target_xml_name.get().strip():
            names = [self.var_te_target_xml_name.get().strip()]
        else:
            names = self._get_selected_te_xml_names()

        paths: list[Path] = []
        seen: set[str] = set()
        if translated_mod and names:
            for name in names:
                p = (Path(translated_mod) / "localization" / name).resolve()
                key = str(p).lower()
                if key in seen or not p.exists():
                    continue
                seen.add(key)
                paths.append(p)

        target_file = self.var_target_file.get().strip()
        if target_file:
            p = Path(target_file).resolve()
            key = str(p).lower()
            if p.exists() and key not in seen:
                paths.append(p)
        return paths

    def _schedule_editor_preview_refresh(self, *, delay_ms: int | None = None) -> None:
        if delay_ms is None:
            delay_ms = self._EDITOR_FILTER_DEBOUNCE_MS
        job = getattr(self, "_editor_filter_refresh_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._editor_filter_refresh_job = self.after(delay_ms, self._run_scheduled_editor_preview_refresh)

    def _run_scheduled_editor_preview_refresh(self) -> None:
        self._editor_filter_refresh_job = None
        self._refresh_editor_preview()

    def _schedule_editor_stats_refresh(self, filtered_count: int, total_count: int) -> None:
        job = getattr(self, "_editor_stats_refresh_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        generation = int(getattr(self, "_editor_refresh_generation", 0))
        self._editor_stats_refresh_job = self.after_idle(
            lambda: self._run_editor_stats_refresh(generation, filtered_count, total_count)
        )

    def _run_editor_stats_refresh(self, generation: int, filtered_count: int, total_count: int) -> None:
        self._editor_stats_refresh_job = None
        if generation != int(getattr(self, "_editor_refresh_generation", 0)):
            return
        undo_count = sum(1 for e in self._editor_undo_stack if not self._is_editor_group_marker(e[0]))
        redo_count = sum(1 for e in self._editor_redo_stack if not self._is_editor_group_marker(e[0]))
        heavy_suffix = ""
        if filtered_count >= self._EDITOR_TREEVIEW_HEAVY_ROWS:
            heavy_suffix = "  treeview: heavy"
        self.var_editor_status.set(
            f"rows: {filtered_count}/{total_count}  dirty: {len(self._editor_dirty_values)}  "
            f"undo: {undo_count}  redo: {redo_count}{heavy_suffix}"
        )
        all_rows = self._editor_rows_all
        if not total_count:
            self.var_editor_progress.set("")
            return
        cnt: dict[str, int] = {}
        for r in all_rows:
            cnt[str(r.get("status", ""))] = cnt.get(str(r.get("status", "")), 0) + 1

        def _pct(v: int) -> str:
            return f"{v/total_count*100:.0f}%"

        parts = []
        for key_st, label in (
            ("same", self._t("status_same_label", default="Same")),
            ("skipped", self._t("status_skipped_label", default="Skipped")),
            ("untranslated", self._t("status_untranslated_label", default="Untranslated")),
            ("blank_target", self._t("status_blank_target_label", default="Blank Target")),
            ("different", self._t("status_different_label", default="Different")),
            ("missing_source", self._t("status_missing_source_label", default="Source Missing")),
            ("missing_target", self._t("status_missing_target_label", default="Target Missing")),
        ):
            v = cnt.get(key_st, 0)
            parts.append(f"{label}:{v}({_pct(v)})")
        self.var_editor_progress.set(
            "  ".join(parts)
            + "  "
            + self._t("total_count_label", default="Total:{count}").format(count=total_count)
        )

    def _editor_row_filter_score(
        self,
        row: dict[str, object],
        include_terms: list[str],
        exclude_terms: list[str],
        include_status: set[str],
        exclude_status: set[str],
        threshold: float,
    ) -> float | None:
        status = str(row.get("status", "")).strip().lower()
        if include_status and status not in include_status:
            return None
        if exclude_status and status in exclude_status:
            return None
        haystacks = [
            str(row.get("file_name", "")),
            str(row.get("sid", "")),
            str(row.get("source_text", "")),
            str(row.get("text", "")),
            str(row.get("status", "")),
        ]
        include_scores: list[float] = []
        for term in include_terms:
            score = best_text_score(term, haystacks)
            if score < threshold:
                return None
            include_scores.append(score)
        for term in exclude_terms:
            if best_text_score(term, haystacks) >= threshold:
                return None
        if not include_terms:
            return 0.0
        return sum(include_scores) / float(len(include_scores))

    def _filtered_editor_rows(self) -> list[dict[str, object]]:
        raw = self.var_editor_filter.get().strip()
        include_terms, exclude_terms, include_status, exclude_status = self._parse_editor_filter_query(raw)
        if not include_terms and not exclude_terms and not include_status and not exclude_status:
            return list(self._editor_rows_all)
        threshold = self._editor_fuzzy_threshold_value()
        scored: list[tuple[float, int, dict[str, object]]] = []
        filtered_only: list[dict[str, object]] = []
        for row in self._editor_rows_all:
            score = self._editor_row_filter_score(
                row,
                include_terms,
                exclude_terms,
                include_status,
                exclude_status,
                threshold,
            )
            if score is None:
                continue
            if not include_terms:
                filtered_only.append(row)
                continue
            scored.append((score, len(scored), row))
        if not include_terms:
            return filtered_only
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [row for _, _, row in scored]

    @staticmethod
    def _parse_editor_filter_query(raw: str) -> tuple[list[str], list[str], set[str], set[str]]:
        include_status: set[str] = set()
        exclude_status: set[str] = set()
        include_terms: list[str] = []
        exclude_terms: list[str] = []
        for token in str(raw or "").split():
            t = token.strip()
            if not t:
                continue
            neg = t.startswith("-")
            core = t[1:] if neg else t
            low = core.lower()
            if low.startswith("status:"):
                body = low[len("status:") :].strip()
                if not body:
                    continue
                for st in body.split(","):
                    status = st.strip()
                    if not status:
                        continue
                    if neg:
                        exclude_status.add(status)
                    else:
                        include_status.add(status)
                continue
            if neg:
                exclude_terms.append(core)
            else:
                include_terms.append(core)
        return include_terms, exclude_terms, include_status, exclude_status

    def _refresh_editor_preview(self) -> None:
        selected_key = self._editor_selected_key
        rows = self._filtered_editor_rows()
        self._editor_refresh_generation = int(getattr(self, "_editor_refresh_generation", 0)) + 1
        self.tv_editor.delete(*self.tv_editor.get_children())
        self._editor_iid_to_key = {}
        self._editor_key_to_iid = {}
        for idx, row in enumerate(rows, start=1):
            key = str(row.get("key", ""))
            iid = f"e{idx}"
            values, tag = self._editor_treeview_payload(row)
            self.tv_editor.insert(
                "",
                "end",
                iid=iid,
                values=values,
                tags=(tag,) if tag else (),
            )
            self._editor_iid_to_key[iid] = key
            self._editor_key_to_iid[key] = iid

        if selected_key:
            self._focus_editor_row_by_key(selected_key)
        elif rows:
            first_iid = next(iter(self._editor_iid_to_key.keys()), "")
            if first_iid:
                self.tv_editor.selection_set(first_iid)
                self.tv_editor.focus(first_iid)
                self._editor_selected_key = self._editor_iid_to_key.get(first_iid, "")

        self._sync_editor_text_from_selected()
        self._schedule_editor_stats_refresh(len(rows), len(self._editor_rows_all))

    def _editor_treeview_payload(self, row: dict[str, object]) -> tuple[tuple[object, ...], str]:
        key = str(row.get("key", ""))
        sid_occ = f"{row.get('sid', '')}#{row.get('occurrence', 0)}"
        source_disp = str(row.get("source_text", "")).replace("\n", "\\n")
        target_disp = str(row.get("text", "")).replace("\n", "\\n")
        status = str(row.get("status", ""))
        changed = "*" if key in self._editor_dirty_values else ""
        tag = (
            f"status_{status}"
            if status in ("untranslated", "blank_target", "skipped", "missing_target", "missing_source", "different")
            else ""
        )
        return (row.get("file_name", ""), sid_occ, source_disp, target_disp, status, changed), tag

    def _refresh_editor_row_or_preview(self, key: str) -> bool:
        if not key or self.var_editor_filter.get().strip():
            return False
        row = self._get_editor_row_by_key(key)
        iid = self._editor_key_to_iid.get(key, "")
        if row is None or not iid or not self.tv_editor.exists(iid):
            return False
        values, tag = self._editor_treeview_payload(row)
        self.tv_editor.item(iid, values=values, tags=(tag,) if tag else ())
        self._schedule_editor_stats_refresh(len(self._editor_rows_all), len(self._editor_rows_all))
        return True

    def _editor_jump_untranslated(self, forward: bool = True) -> None:
        """F3/Shift+F3: jump to next/prev untranslated, blank_target, or missing_target row."""
        _JUMP_STATUSES = {"untranslated", "blank_target", "missing_target"}
        iids = list(self._editor_iid_to_key.keys())
        if not iids:
            return
        current_iid = self.tv_editor.focus() or (self.tv_editor.selection()[0] if self.tv_editor.selection() else "")
        try:
            cur_idx = iids.index(current_iid) if current_iid in iids else -1
        except ValueError:
            cur_idx = -1
        step = 1 if forward else -1
        n = len(iids)
        for i in range(1, n + 1):
            idx = (cur_idx + i * step) % n
            iid = iids[idx]
            key = self._editor_iid_to_key.get(iid, "")
            row = self._get_editor_row_by_key(key)
            if row and str(row.get("status", "")) in _JUMP_STATUSES:
                self.tv_editor.selection_set(iid)
                self.tv_editor.focus(iid)
                self.tv_editor.see(iid)
                self._editor_selected_key = key
                self._sync_editor_text_from_selected()
                return

    def _focus_editor_row_by_key(self, key: str) -> None:
        if not key:
            return
        iid = self._editor_key_to_iid.get(key, "")
        if iid and self.tv_editor.exists(iid):
            self.tv_editor.selection_set(iid)
            self.tv_editor.focus(iid)
            self.tv_editor.see(iid)
            self._editor_selected_key = key
            return
        for iid, mapped in self._editor_iid_to_key.items():
            if mapped != key:
                continue
            self.tv_editor.selection_set(iid)
            self.tv_editor.focus(iid)
            self.tv_editor.see(iid)
            self._editor_selected_key = key
            return

    def _get_editor_selected_key(self) -> str:
        sel = self.tv_editor.selection()
        if sel:
            iid = str(sel[0])
            return self._editor_iid_to_key.get(iid, "")
        iid = self.tv_editor.focus()
        if iid:
            return self._editor_iid_to_key.get(str(iid), "")
        return ""

    def _sync_editor_text_from_selected(self) -> None:
        key = self._get_editor_selected_key() or self._editor_selected_key
        if not key:
            self.var_editor_detail.set(self._t("none_selected_status", default="None Selected"))
            self.var_editor_source_header.set("-")
            self._set_editor_source_preview("")
            if hasattr(self, "txt_editor_body"):
                self._editor_suspend_auto_apply = True
                try:
                    self.txt_editor_body.delete("1.0", "end")
                    self.txt_editor_body.edit_modified(False)
                finally:
                    self._editor_suspend_auto_apply = False
            return

        row = self._get_editor_row_by_key(key)
        if row is None:
            self.var_editor_detail.set(self._t("none_selected_status", default="None Selected"))
            self.var_editor_source_header.set("-")
            self._set_editor_source_preview("")
            return

        self._editor_selected_key = key
        text = str(row.get("text", ""))
        source_text = str(row.get("source_text", ""))
        status = str(row.get("status", ""))
        self._set_editor_source_preview(source_text)
        if hasattr(self, "txt_editor_body"):
            cur = self.txt_editor_body.get("1.0", "end-1c")
            if cur != text:
                self._editor_suspend_auto_apply = True
                try:
                    self.txt_editor_body.delete("1.0", "end")
                    self.txt_editor_body.insert("1.0", text)
                    self.txt_editor_body.edit_modified(False)
                finally:
                    self._editor_suspend_auto_apply = False
            # missing_target rows are display-only; disable the edit buffer.
            self.txt_editor_body.configure(
                state="disabled" if status == "missing_target" else "normal"
            )
        file_name = str(row.get("file_name", ""))
        sid = str(row.get("sid", ""))
        occ = int(row.get("occurrence", 0))
        changed = "*" if key in self._editor_dirty_values else "-"
        xml_path = str(row.get("xml_path", ""))
        src_path = None
        src_info = getattr(self, "_editor_tgt_to_src_info", {}).get(xml_path)
        if isinstance(src_info, tuple):
            src_path = src_info[0]
        source_file_name = Path(str(src_path)).name if src_path else "-"
        target_file_name = file_name
        if str(key).startswith("missing::"):
            source_file_name = file_name
            target_file_name = "-"
        self.var_editor_source_header.set(
            f"target: {target_file_name}  source: {source_file_name}  id: {sid}#{occ}"
        )
        self.var_editor_detail.set(
            f"target:{target_file_name}  source:{source_file_name}  {sid}#{occ}  status:{status}  dirty:{changed}"
        )

    @staticmethod
    def _is_format_only(text: str) -> bool:
        """Return True if *text* consists entirely of format/parameter tokens with no translatable content.

        Patterns stripped:
        - Printf-style: %s %d %0.2f etc.
        - DD substitution tokens: {HERO_NAME} {?actor} {0} etc.
        - Whitespace, numbers, punctuation
        """
        stripped = re.sub(r"%[-+0-9.*]*[a-zA-Z]", "", text)  # printf specifiers
        stripped = re.sub(r"\{[^}]*\}", "", stripped)         # substitution tokens
        stripped = re.sub(r"[^A-Za-z\u3040-\u9fff\uac00-\ud7af]", "", stripped)
        return stripped == ""

    @staticmethod
    def _derive_editor_status(source_text: str, target_text: str) -> str:
        if not source_text:
            return "missing_source"
        if not str(target_text or "").strip():
            return "blank_target"
        if source_text == target_text:
            # If the text is only format codes/parameters, it needs no translation
            stripped = re.sub(r"%[-+0-9.*]*[a-zA-Z]", "", source_text)
            stripped = re.sub(r"\{[^}]*\}", "", stripped)
            stripped = re.sub(r"[^A-Za-z\u3040-\u9fff\uac00-\ud7af]", "", stripped)
            if stripped:
                return "untranslated"
            return "same"
        return "different"

    def _flush_editor_buffer_to_selected(
        self,
        *,
        record_history: bool = True,
        clear_redo: bool = True,
    ) -> bool:
        if not hasattr(self, "txt_editor_body"):
            return False
        key = self._editor_selected_key
        if not key:
            return False
        row = self._get_editor_row_by_key(key)
        if row is None:
            return False
        new_text = self.txt_editor_body.get("1.0", "end-1c")
        return self._apply_editor_value(
            key,
            new_text,
            record_history=record_history,
            clear_redo=clear_redo,
        )

    def _editor_has_pending_buffer_change(self) -> bool:
        if not hasattr(self, "txt_editor_body"):
            return False
        key = self._editor_selected_key
        if not key:
            return False
        row = self._get_editor_row_by_key(key)
        if row is None:
            return False
        current = self.txt_editor_body.get("1.0", "end-1c")
        return current != str(row.get("text", ""))

    def _cancel_editor_auto_apply_job(self) -> None:
        job = getattr(self, "_editor_auto_apply_job", None)
        if job is None:
            return
        try:
            self.after_cancel(job)
        except Exception:
            pass
        self._editor_auto_apply_job = None

    def _schedule_editor_auto_apply(self) -> None:
        self._cancel_editor_auto_apply_job()
        self._editor_auto_apply_job = self.after(150, self._run_editor_auto_apply_job)

    def _run_editor_auto_apply_job(self) -> None:
        self._editor_auto_apply_job = None
        self.run_editor_apply_current()

    def _on_editor_text_modified(self, _event=None):
        if not hasattr(self, "txt_editor_body"):
            return
        try:
            modified = bool(self.txt_editor_body.edit_modified())
        except Exception:
            modified = True
        if not modified:
            return
        try:
            self.txt_editor_body.edit_modified(False)
        except Exception:
            pass
        if self._editor_suspend_auto_apply:
            return
        self._schedule_editor_auto_apply()

    def _on_editor_row_selected(self, _event=None) -> None:
        if self._editor_suppress_select_event:
            return

        self._cancel_editor_auto_apply_job()
        prev_key = self._editor_selected_key
        new_key = self._get_editor_selected_key()
        changed = self._flush_editor_buffer_to_selected(record_history=True, clear_redo=True)

        if changed:
            updated = self._refresh_editor_row_or_preview(prev_key)
            if not updated:
                self._refresh_editor_preview()
            if new_key and not updated:
                self._editor_suppress_select_event = True
                try:
                    self._focus_editor_row_by_key(new_key)
                finally:
                    self._editor_suppress_select_event = False
        self._sync_editor_text_from_selected()

    def run_editor_apply_current(self):
        self._cancel_editor_auto_apply_job()
        key = self._get_editor_selected_key() or self._editor_selected_key
        if not key:
            return
        if not hasattr(self, "txt_editor_body"):
            return
        new_text = self.txt_editor_body.get("1.0", "end-1c")
        changed = self._apply_editor_value(
            key,
            new_text,
            record_history=True,
            clear_redo=True,
        )
        if not changed:
            self._sync_editor_text_from_selected()
            return
        self._editor_selected_key = key
        if not self._refresh_editor_row_or_preview(key):
            self._refresh_editor_preview()
        self._sync_editor_text_from_selected()

    def _on_editor_ctrl_s(self, _event=None):
        self.run_editor_apply_current()
        self.run_editor_save_targets()
        return "break"

    def _on_editor_ctrl_shift_s(self, _event=None):
        self.run_editor_apply_current()
        self.run_editor_save_as_targets()
        return "break"

    def _on_editor_ctrl_f(self, event=None):
        self._editor_bulk_replace_in_targets(self._editor_search_prefill_widget(event))
        return "break"

    def _on_editor_ctrl_h(self, event=None):
        self._editor_bulk_replace_in_targets(self._editor_search_prefill_widget(event), focus_replace=True)
        return "break"

    def _on_editor_ctrl_l(self, _event=None):
        if hasattr(self, "ent_editor_filter"):
            self.ent_editor_filter.focus_set()
            self.ent_editor_filter.selection_range(0, "end")
        return "break"

    def _on_editor_ctrl_enter(self, _event=None):
        self.run_editor_apply_current()
        return "break"

    def _get_current_editor_mt_row(self) -> tuple[str, dict[str, object]]:
        key = self._get_editor_selected_key() or self._editor_selected_key
        if not key:
            raise ValueError(self._t("edit_row_select_please_set", default="Select an editor row first!"))
        row = self._get_editor_row_by_key(key)
        if row is None:
            raise ValueError(self._t("selected_row", default="Could not retrieve information for the selected row."))
        return key, row

    @staticmethod
    def _to_google_lang_code(lang: str) -> str:
        base = str(lang or "").strip().lower()
        table = {
            "english": "en",
            "japanese": "ja",
            "koreana": "ko",
            "korean": "ko",
            "french": "fr",
            "german": "de",
            "spanish": "es",
            "russian": "ru",
            "schinese": "zh-CN",
            "tchinese": "zh-TW",
            "portuguese": "pt",
        }
        if base in table:
            return table[base]
        if base in ("jp",):
            return "ja"
        if base in ("kr",):
            return "ko"
        if base in ("cn",):
            return "zh-CN"
        if base in ("tw",):
            return "zh-TW"
        if 2 <= len(base) <= 5 and all(ch.isalpha() or ch in "-_" for ch in base):
            return base.replace("_", "-")
        return base or "auto"

    def _open_google_translate_for_current_row(self) -> None:
        self.run_editor_apply_current()
        _, row = self._get_current_editor_mt_row()
        source_text = str(row.get("source_text", "")).strip()
        if not source_text:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_text_row_translation", default="Rows with empty source text cannot be translated."))
            return
        sl = self._to_google_lang_code(self.var_source_lang.get())
        tl = self._to_google_lang_code(self.var_target_lang.get())
        query = urllib.parse.urlencode(
            {
                "sl": sl or "auto",
                "tl": tl or "ja",
                "text": source_text,
                "op": "translate",
            }
        )
        url = f"https://translate.google.com/?{query}"
        try:
            webbrowser.open_new_tab(url)
        except Exception as e:
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                f"{self._t('google_translate_open_failed', default='Failed to open Google Translate:')}\n{e}",
            )
            return
        self._log(f"[mt-row] open google-web: {row.get('sid', '')}#{row.get('occurrence', 0)}\n")

    def _run_mt_for_current_row(self) -> None:
        self.run_editor_apply_current()
        key, row = self._get_current_editor_mt_row()
        source_text = str(row.get("source_text", "")).strip()
        if not source_text:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_text_row_translation", default="Rows with empty source text cannot be translated."))
            return
        source_lang = self.var_source_lang.get().strip()
        target_lang = self.var_target_lang.get().strip()
        if not source_lang or not target_lang:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_lang_target_lang_please_set", default="Set source_lang / target_lang first!"))
            return
        provider = self.var_mt_provider.get().strip().lower()
        api_key = self.var_mt_api_key.get().strip()
        model = self.var_mt_model.get().strip()
        base_url = self.var_mt_base_url.get().strip()
        if provider in ("openai", "deepl") and not api_key:
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                self._t(
                    "provider_api_key_please_set",
                    default="Set the API key for {provider} first!",
                ).format(provider=provider),
            )
            return
        self._persist_mt_credentials(provider=provider, api_key=api_key, base_url=base_url)
        cfg = MTProviderConfig(
            provider=provider,
            api_key=api_key,
            model=model,
            base_url=base_url,
        )
        sid = str(row.get("sid", ""))
        occ = int(row.get("occurrence", 0))

        def task(progress_cb=None):
            _ = progress_cb
            self._ui_queue.put(("log", "\n[mt-row] start\n"))
            translated = test_mt_provider_translation(
                provider_config=cfg,
                text=source_text,
                source_lang=source_lang,
                target_lang=target_lang,
            )
            self._ui_queue.put(("editor_apply_row_mt", key, translated, sid, occ, provider))
            self._ui_queue.put(("log", f"[mt-row] provider={provider}\n"))
            self._ui_queue.put(("log", "[mt-row] done\n\n"))

        self._run_in_worker(task)

    def _run_mt_popup_for_current_row(self) -> None:
        ans = messagebox.askyesnocancel(
            self._t("this_row_translation_title", default="Machine Translate This Row"),
            self._t(
                "this_row_translation_prompt",
                default="Yes: run with the configured machine translation\nNo: open Google Translate (Web)\nCancel: do nothing",
            ),
        )
        if ans is None:
            return
        if ans:
            self._run_mt_for_current_row()
            return
        self._open_google_translate_for_current_row()

    def _run_mt_from_editor_context(self) -> None:
        self.run_editor_apply_current()
        self.run_machine_translate()

    def _on_editor_source_right_click(self, event) -> str:
        if hasattr(self, "editor_source_menu"):
            # Show/hide unmark item based on selected row status
            key = self._get_editor_selected_key() or self._editor_selected_key
            row = self._get_editor_row_by_key(key) if key else None
            is_skipped = row is not None and str(row.get("status", "")) == "skipped"
            try:
                if is_skipped:
                    self.editor_source_menu.entryconfigure(
                        self._t("translation", default="Remove Do-Not-Translate Mark"),
                        state="normal",
                    )
                    self.editor_source_menu.entryconfigure(
                        self._t("translation_s_id", default="Mark as Do Not Translate (This SID Only)"),
                        state="disabled",
                    )
                    self.editor_source_menu.entryconfigure(
                        self._t("translation_source", default="Mark as Do Not Translate (Same Source Text Too)"),
                        state="disabled",
                    )
                else:
                    self.editor_source_menu.entryconfigure(
                        self._t("translation", default="Remove Do-Not-Translate Mark"),
                        state="disabled",
                    )
                    self.editor_source_menu.entryconfigure(
                        self._t("translation_s_id", default="Mark as Do Not Translate (This SID Only)"),
                        state="normal",
                    )
                    self.editor_source_menu.entryconfigure(
                        self._t("translation_source", default="Mark as Do Not Translate (Same Source Text Too)"),
                        state="normal",
                    )
            except Exception:
                pass
            try:
                self.editor_source_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.editor_source_menu.grab_release()
        return "break"

    def _on_editor_text_right_click(self, event) -> str:
        if hasattr(self, "editor_text_menu"):
            try:
                self.editor_text_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.editor_text_menu.grab_release()
        return "break"

    def _get_editor_row_by_key(self, key: str) -> dict[str, object | None]:
        for row in self._editor_rows_all:
            if str(row.get("key", "")) == key:
                return row
        return None

    def _apply_editor_value(
        self,
        key: str,
        new_text: str,
        *,
        record_history: bool = False,
        clear_redo: bool = False,
    ) -> bool:
        if str(key).startswith("missing::"):
            return False
        row = self._get_editor_row_by_key(key)
        if row is None:
            return False

        cur_text = str(row.get("text", ""))
        if cur_text == new_text:
            return False

        if record_history:
            self._editor_undo_stack.append((key, cur_text, new_text))
        if clear_redo:
            self._editor_redo_stack.clear()

        row["text"] = new_text
        src_text = str(row.get("source_text", ""))
        xml_path = str(row.get("xml_path", ""))
        sid = str(row.get("sid", ""))
        new_status = self._derive_editor_status(src_text, new_text)
        if new_status == "untranslated" and self._is_skip_marked(xml_path, sid, src_text):
            new_status = "skipped"
        row["status"] = new_status
        orig = self._editor_original_values.get(key, "")
        if new_text == orig:
            self._editor_dirty_values.pop(key, None)
        else:
            self._editor_dirty_values[key] = new_text
        return True

    @staticmethod
    def _is_editor_group_marker(key: str) -> bool:
        return str(key) in {"__group_start__", "__group_end__"}

    def _push_editor_undo_group_start(self) -> None:
        """Start a grouped undo block for batch operations."""
        self._editor_undo_stack.append(("__group_start__", "", ""))
        self._editor_redo_stack.clear()

    def _close_editor_undo_group(self, applied_count: int) -> None:
        if applied_count > 0:
            self._editor_undo_stack.append(("__group_end__", "", ""))
            return
        if self._editor_undo_stack and self._editor_undo_stack[-1][0] == "__group_start__":
            self._editor_undo_stack.pop()

    def run_editor_undo(self):
        self._cancel_editor_auto_apply_job()
        self._cancel_editor_inline_edit()
        if not self._editor_undo_stack:
            return
        top = self._editor_undo_stack[-1]
        if top[0] == "__group_start__":
            self._editor_undo_stack.pop()
            self._refresh_editor_preview()
            return
        if top[0] == "__group_end__":
            self._editor_undo_stack.pop()
            batch: list[tuple[str, str, str]] = []
            while self._editor_undo_stack and self._editor_undo_stack[-1][0] != "__group_start__":
                batch.append(self._editor_undo_stack.pop())
            if self._editor_undo_stack and self._editor_undo_stack[-1][0] == "__group_start__":
                self._editor_undo_stack.pop()
            last_key = ""
            for key, old_text, new_text in batch:
                if self._apply_editor_value(key, old_text, record_history=False):
                    self._editor_redo_stack.append((key, old_text, new_text))
                last_key = key
            if batch:
                self._editor_redo_stack.append(("__group_start__", "", ""))
                self._editor_redo_stack.extend(reversed(batch))
                self._editor_redo_stack.append(("__group_end__", "", ""))
            if last_key:
                self._editor_selected_key = last_key
        else:
            key, old_text, new_text = self._editor_undo_stack.pop()
            if self._apply_editor_value(key, old_text, record_history=False):
                self._editor_redo_stack.append((key, old_text, new_text))
            self._editor_selected_key = key
        self._refresh_editor_preview()

    def run_editor_redo(self):
        self._cancel_editor_auto_apply_job()
        self._cancel_editor_inline_edit()
        if not self._editor_redo_stack:
            return
        top = self._editor_redo_stack[-1]
        if top[0] == "__group_start__":
            self._editor_redo_stack.pop()
            self._refresh_editor_preview()
            return
        if top[0] == "__group_end__":
            self._editor_redo_stack.pop()
            batch: list[tuple[str, str, str]] = []
            while self._editor_redo_stack and self._editor_redo_stack[-1][0] != "__group_start__":
                batch.append(self._editor_redo_stack.pop())
            if self._editor_redo_stack and self._editor_redo_stack[-1][0] == "__group_start__":
                self._editor_redo_stack.pop()
            last_key = ""
            for key, old_text, new_text in reversed(batch):
                if self._apply_editor_value(key, new_text, record_history=False):
                    self._editor_undo_stack.append((key, old_text, new_text))
                last_key = key
            if batch:
                self._editor_undo_stack.append(("__group_start__", "", ""))
                self._editor_undo_stack.extend(reversed(batch))
                self._editor_undo_stack.append(("__group_end__", "", ""))
            if last_key:
                self._editor_selected_key = last_key
        else:
            key, old_text, new_text = self._editor_redo_stack.pop()
            if self._apply_editor_value(key, new_text, record_history=False):
                self._editor_undo_stack.append((key, old_text, new_text))
            self._editor_selected_key = key
        self._refresh_editor_preview()

    def _on_editor_ctrl_z(self, _event=None):
        self.run_editor_undo()
        return "break"

    def _on_editor_ctrl_y(self, _event=None):
        self.run_editor_redo()
        return "break"

