
import json
import os
import shutil
import urllib.parse
import webbrowser
import xml.etree.ElementTree as ET
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from lxml import etree as LET

from ...core.xml import find_language, iter_entries_with_id, load_tree, write_tree
from ..validators import localize_validation_error, validate_localization_xml_dir

class WorkspaceMixin:
    """Workspace and project file helpers for the GUI."""

    def _load_te_file_pair_map(self) -> dict[str, str]:
        translated_mod_dir = self.var_translated_mod_dir.get().strip()
        if not translated_mod_dir:
            return {}
        p = (Path(translated_mod_dir).expanduser().resolve() / "file_pair_map.json").resolve()
        if not p.exists():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(data, dict):
            return {}
        out: dict[str, str] = {}
        for raw_target, raw_source in data.items():
            target_name = Path(str(raw_target or "")).name.strip()
            source_name = Path(str(raw_source or "")).name.strip()
            if not target_name or not source_name:
                continue
            out[target_name] = source_name
        return out

    def _refresh_mod_pair_cache_widget(self) -> None:
        labels: list[str] = []
        label_to_index: dict[str, int] = {}
        used: dict[str, int] = {}
        for idx, item in enumerate(self._mod_pair_cache):
            base = self._cache_entry_label(item)
            n = used.get(base, 0) + 1
            used[base] = n
            label = base if n == 1 else f"{base} ({n})"
            labels.append(label)
            label_to_index[label] = idx
        self._mod_cache_labels = labels
        self._mod_cache_label_to_index = label_to_index
        if hasattr(self, "cmb_mod_cache"):
            self.cmb_mod_cache.configure(values=labels)
            cur = self.var_mod_cache_selected.get().strip()
            if cur not in labels:
                self.var_mod_cache_selected.set(labels[0] if labels else "")
        self._rebuild_file_load_menu()

    def _rebuild_file_load_menu(self) -> None:
        if not hasattr(self, "menu_file_recent_workspace"):
            return
        self.menu_file_recent_workspace.delete(0, "end")
        if not self._mod_pair_cache:
            self.menu_file_recent_workspace.add_command(
                label=self._t("no_recent_workspaces", default="最近の作業スペースなし"),
                state="disabled",
            )
            return
        for idx, item in enumerate(self._mod_pair_cache):
            label = (
                self._mod_cache_labels[idx]
                if idx < len(getattr(self, "_mod_cache_labels", []))
                else self._cache_entry_label(item)
            )
            if idx < self._RECENT_WORKSPACES_MAX_ITEMS:
                self.menu_file_recent_workspace.add_command(
                    label=label,
                    command=lambda i=idx: self._load_mod_cache_from_menu(i),
                )

    def _open_translate_editor_tab(self) -> None:
        if not hasattr(self, "notebook") or not hasattr(self, "tab_translate_editor"):
            return
        self.notebook.select(self.tab_translate_editor)

    def _open_mod_folder(self, mod_dir: str, label: str) -> None:
        p = Path(mod_dir).expanduser().resolve() if mod_dir else None
        if not p or not p.is_dir():
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                f"{label}{self._t('is_not_set_or_does_not_exist', default='が未設定か、存在しません。')}",
            )
            return
        os.startfile(str(p))

    def _open_translated_mod_folder(self) -> None:
        self._open_mod_folder(
            self.var_translated_mod_dir.get().strip(),
            self._t("translated_mod_dir", default="翻訳modフォルダ"),
        )

    def _open_source_mod_folder(self) -> None:
        self._open_mod_folder(
            self.var_source_mod_dir.get().strip(),
            self._t("source_mod_dir_2", default="原語modフォルダ"),
        )

    def _open_dd_root_folder(self) -> None:
        self._open_mod_folder(
            self.var_dd_root.get().strip(),
            self._t("dd_dir_darkestdungeon", default="DDルートフォルダ（DarkestDungeon）"),
        )

    def _refresh_view_menu_mod_actions(self, *_args) -> None:
        if not hasattr(self, "menu_view"):
            return
        dd_raw = self.var_dd_root.get().strip()
        t_raw = self.var_translated_mod_dir.get().strip()
        s_raw = self.var_source_mod_dir.get().strip()
        dd = Path(dd_raw).expanduser() if dd_raw else None
        t = Path(t_raw).expanduser() if t_raw else None
        s = Path(s_raw).expanduser() if s_raw else None
        st_dd = "normal" if (dd and dd.is_dir()) else "disabled"
        st_t = "normal" if (t and t.is_dir()) else "disabled"
        st_s = "normal" if (s and s.is_dir()) else "disabled"
        if hasattr(self, "_menu_view_open_dd_root_idx"):
            self.menu_view.entryconfigure(self._menu_view_open_dd_root_idx, state=st_dd)
        if hasattr(self, "_menu_view_open_translated_idx"):
            self.menu_view.entryconfigure(self._menu_view_open_translated_idx, state=st_t)
        if hasattr(self, "_menu_view_open_source_idx"):
            self.menu_view.entryconfigure(self._menu_view_open_source_idx, state=st_s)

    def _load_mod_cache_from_menu(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._mod_pair_cache):
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("selected_mod_cache_not_found", default="選択したmodキャッシュが見つかりません。"))
            return
        self._open_translate_editor_tab()
        labels = getattr(self, "_mod_cache_labels", [])
        if idx < len(labels):
            self.var_mod_cache_selected.set(labels[idx])
        item = self._mod_pair_cache[idx]
        self._apply_mod_cache_item(item)

    def _apply_mod_cache_item(self, item: dict[str, str]) -> None:
        source_mod_dir = str(item.get("source_mod_dir", "")).strip()
        translated_mod_dir = str(item.get("translated_mod_dir", "")).strip()
        if not source_mod_dir or not translated_mod_dir:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("mod_cache_path", default="modキャッシュに必要なパスがありません。"))
            return
        if not self._confirm_editor_unsaved_changes(discard_on_continue=True):
            return
        self._set_path_with_history("translated_mod", self.var_translated_mod_dir, translated_mod_dir, save=False)
        self._set_path_with_history("source_mod", self.var_source_mod_dir, source_mod_dir, save=False)
        self.var_loc2_prefix.set(self._sanitize_loc2_prefix(str(item.get("loc2_prefix", ""))))
        self._save_settings()
        self._load_translate_editor_folders(confirm_unsaved=False)
        self._log(f"[translateEditor/cache] selected={self._cache_entry_label(item)}\n")

    @staticmethod
    def _ask_directory_on_dialog(dialog: tk.Toplevel, title: str, var: tk.StringVar) -> None:
        p = filedialog.askdirectory(parent=dialog, title=title)
        if p:
            var.set(p)

    def _open_workspace_load_dialog(self) -> None:
        self._refresh_mod_pair_cache_widget()

        dlg = tk.Toplevel(self)
        dlg.title(self._t("load_workspace_title", default="作業スペース読み込み"))
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)

        var_mode = tk.StringVar(value="cache" if self._mod_pair_cache else "manual")
        labels = list(getattr(self, "_mod_cache_labels", []))
        var_cache = tk.StringVar(value=labels[0] if labels else "")
        var_translated = tk.StringVar(value=self.var_translated_mod_dir.get().strip())
        var_source = tk.StringVar(value=self.var_source_mod_dir.get().strip())

        pad = 8
        frm = ttk.Frame(dlg)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        cache_box = ttk.LabelFrame(frm, text=self._t("select_from_cache", default="キャッシュから選択"))
        cache_box.pack(fill="x", pady=(0, 8))
        self.rb_load_cache = ttk.Radiobutton(
            cache_box,
            text=self._t("use_recent_workspace", default="最近の作業スペースを使う"),
            variable=var_mode,
            value="cache",
        )
        self.rb_load_cache.grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        cmb_cache = ttk.Combobox(
            cache_box,
            textvariable=var_cache,
            values=labels,
            state="readonly",
            width=42,
        )
        cmb_cache.grid(row=1, column=0, sticky="ew", padx=pad, pady=(0, pad))
        cache_box.columnconfigure(0, weight=1)

        manual_box = ttk.LabelFrame(frm, text=self._t("specify_manually", default="手動で指定"))
        manual_box.pack(fill="x", pady=(0, 8))
        self.rb_load_manual = ttk.Radiobutton(
            manual_box,
            text=self._t("specify_translation_mod_source_mod", default="翻訳mod / 原語mod を指定する"),
            variable=var_mode,
            value="manual",
        )
        self.rb_load_manual.grid(row=0, column=0, columnspan=3, sticky="w", padx=pad, pady=pad)

        ttk.Label(manual_box, text=self._t("translation_mod", default="翻訳mod")).grid(row=1, column=0, sticky="w", padx=pad, pady=pad)
        ent_t = ttk.Entry(manual_box, textvariable=var_translated, width=56)
        ent_t.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)
        btn_t = ttk.Button(
            manual_box,
            text=self._t("browse_button", default="参照"),
            command=lambda: self._ask_directory_on_dialog(dlg, self._t("translated_mod_dir_select", default="翻訳modフォルダを選択"), var_translated),
        )
        btn_t.grid(row=1, column=2, padx=pad, pady=pad)

        ttk.Label(manual_box, text=self._t("source_mod", default="原語mod")).grid(row=2, column=0, sticky="w", padx=pad, pady=pad)
        ent_s = ttk.Entry(manual_box, textvariable=var_source, width=56)
        ent_s.grid(row=2, column=1, sticky="ew", padx=pad, pady=pad)
        btn_s = ttk.Button(
            manual_box,
            text=self._t("browse_button", default="参照"),
            command=lambda: self._ask_directory_on_dialog(dlg, self._t("source_mod_dir_select", default="元modフォルダを選択"), var_source),
        )
        btn_s.grid(row=2, column=2, padx=pad, pady=pad)
        manual_box.columnconfigure(1, weight=1)

        def _refresh_mode_state(*_args):
            use_cache = var_mode.get() == "cache" and bool(labels)
            state_cache = "readonly" if use_cache else "disabled"
            state_manual = "disabled" if use_cache else "normal"
            cmb_cache.configure(state=state_cache)
            for w in (ent_t, btn_t, ent_s, btn_s):
                w.configure(state=state_manual)
            if not labels:
                self.rb_load_cache.configure(state="disabled")
                self.rb_load_manual.configure(state="normal")
                var_mode.set("manual")

        def _apply_workspace() -> None:
            mode = var_mode.get().strip().lower()
            if mode == "cache":
                label = var_cache.get().strip()
                idx = self._mod_cache_label_to_index.get(label)
                if idx is None:
                    messagebox.showerror(self._t("error_msg", default="エラー"), self._t("cache_select", default="キャッシュを選択してね！"), parent=dlg)
                    return
                dlg.destroy()
                self._load_mod_cache_from_menu(idx)
                return

            translated = var_translated.get().strip()
            source = var_source.get().strip()
            if not translated or not source:
                messagebox.showerror(
                    self._t("error_msg", default="エラー"),
                    self._t("translated_mod_dir_source_mod_dir_please_set", default="翻訳modフォルダと原語modフォルダを指定してね！"),
                    parent=dlg,
                )
                return
            if not self._confirm_editor_unsaved_changes(discard_on_continue=True):
                return
            dlg.destroy()
            self._open_translate_editor_tab()
            self._set_path_with_history(
                "translated_mod",
                self.var_translated_mod_dir,
                translated,
                save=False,
            )
            self._set_path_with_history(
                "source_mod",
                self.var_source_mod_dir,
                source,
                save=False,
            )
            self._save_settings()
            self._load_translate_editor_folders(confirm_unsaved=False)

        btns = ttk.Frame(frm)
        btns.pack(fill="x")
        ttk.Button(btns, text=self._t("cancel_button", default="キャンセル"), command=dlg.destroy).pack(side="right")
        ttk.Button(btns, text=self._t("load_button", default="読み込み"), command=_apply_workspace).pack(side="right", padx=(0, 6))

        cmb_cache.bind("<<ComboboxSelected>>", lambda _e: var_mode.set("cache"))
        var_mode.trace_add("write", _refresh_mode_state)
        _refresh_mode_state()

        dlg.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() // 2) - (dlg.winfo_width() // 2)
        py = self.winfo_rooty() + (self.winfo_height() // 2) - (dlg.winfo_height() // 2)
        dlg.geometry(f"+{max(px, 0)}+{max(py, 0)}")
        dlg.focus_force()

    def _open_loc2_output_dialog(self) -> None:
        self._open_translate_editor_tab()

        dlg = tk.Toplevel(self)
        dlg.title(self._t("loc2_output", default="loc2出力"))
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)

        initial_prefix = self.var_loc2_prefix.get().strip()
        auto_prefix, auto_from = self._auto_loc2_prefix_for_dialog()
        if auto_prefix is not None:
            initial_prefix = auto_prefix
        var_prefix = tk.StringVar(value=initial_prefix)
        pad = 8
        frm = ttk.Frame(dlg)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        info_box = ttk.LabelFrame(frm, text=self._t("current_target", default="現在の対象"))
        info_box.pack(fill="x", pady=(0, 8))
        ttk.Label(
            info_box,
            text=f"{self._t('translation_mod', default='翻訳mod')}: {self.var_translated_mod_dir.get().strip()}",
        ).pack(
            anchor="w", padx=pad, pady=(pad, 2)
        )
        ttk.Label(
            info_box,
            text=f"{self._t('source_mod', default='原語mod')}: {self.var_source_mod_dir.get().strip()}",
        ).pack(
            anchor="w", padx=pad, pady=2
        )
        ttk.Label(info_box, text=f"target_lang: {self.var_target_lang.get().strip() or 'japanese'}").pack(
            anchor="w", padx=pad, pady=(2, pad)
        )

        prefix_box = ttk.LabelFrame(frm, text=self._t("output_settings", default="出力設定"))
        prefix_box.pack(fill="x", pady=(0, 8))
        ttk.Label(prefix_box, text=self._t("loc2_rename_prefix", default="loc2リネームprefix")).pack(anchor="w", padx=pad, pady=(pad, 0))
        ent_prefix = ttk.Entry(prefix_box, textvariable=var_prefix)
        ent_prefix.pack(fill="x", padx=pad, pady=(2, pad))
        if auto_prefix is not None:
            if auto_from == "translated_target":
                hint = self._t("load_translated_mod_localization_target_lang_loc2_settings", default="自動読込: 翻訳mod/localization の target言語 loc2 から設定")
            elif auto_from == "source_source":
                hint = self._t("load_source_mod_localization_source_lang_loc2_settings", default="自動読込: 原語mod/localization の source言語 loc2 から設定")
            else:
                hint = self._t("auto_load_none", default="自動読込: なし")
            ttk.Label(prefix_box, text=hint).pack(anchor="w", padx=pad, pady=(0, pad))

        def _run_loc2() -> None:
            self.var_loc2_prefix.set(self._sanitize_loc2_prefix(var_prefix.get()))
            was_running = self._worker_running
            self.run_autocp(confirm=False)
            if (not was_running) and self._worker_running:
                dlg.destroy()

        btns = ttk.Frame(frm)
        btns.pack(fill="x")
        ttk.Button(btns, text=self._t("cancel_button", default="キャンセル"), command=dlg.destroy).pack(side="right")
        ttk.Button(btns, text=self._t("run_button", default="実行"), command=_run_loc2).pack(side="right", padx=(0, 6))
        ent_prefix.bind("<Return>", lambda _e: _run_loc2())

        dlg.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() // 2) - (dlg.winfo_width() // 2)
        py = self.winfo_rooty() + (self.winfo_height() // 2) - (dlg.winfo_height() // 2)
        dlg.geometry(f"+{max(px, 0)}+{max(py, 0)}")
        ent_prefix.focus_set()

    def _project_xml_candidate_path(self, which: str) -> Path | None:
        key = str(which or "").strip().lower()
        if key == "translated":
            base = self.var_translated_mod_dir.get().strip()
        elif key == "source":
            base = self.var_source_mod_dir.get().strip()
        else:
            return None
        if not base:
            return None
        try:
            return (Path(base).expanduser().resolve() / "project.xml").resolve()
        except Exception:
            return None

    def _open_project_xml_editor_dialog(self) -> None:
        self._open_translate_editor_tab()

        dlg = tk.Toplevel(self)
        dlg.title(self._t("edit_project_xml", default="project.xml編集"))
        dlg.transient(self)
        dlg.geometry("980x680")
        dlg.minsize(760, 500)

        pad = 8
        frm = ttk.Frame(dlg)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        var_path = tk.StringVar(value="")
        var_status = tk.StringVar(value=self._t("not_loaded_status", default="未読込"))

        top = ttk.Frame(frm)
        top.pack(fill="x", pady=(0, pad))
        ttk.Label(top, text=self._t("project_xml", default="project.xml")).grid(row=0, column=0, sticky="w", padx=(0, pad))
        ent_path = ttk.Entry(top, textvariable=var_path)
        ent_path.grid(row=0, column=1, sticky="ew", padx=(0, pad))

        def _set_from_candidate(which: str) -> None:
            p = self._project_xml_candidate_path(which)
            if p is None:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_mod_dir_settings", default="対象modフォルダが未設定です。"), parent=dlg)
                return
            var_path.set(str(p))
            _load_xml()

        def _browse_xml() -> None:
            picked = filedialog.askopenfilename(
                parent=dlg,
                title=self._t("project_xml_select", default="project.xmlを選択"),
                filetypes=[("XML", "*.xml"), ("All", "*.*")],
            )
            if picked:
                var_path.set(picked)
                _load_xml()

        ttk.Button(top, text=self._t("translation_mod", default="翻訳mod"), command=lambda: _set_from_candidate("translated")).grid(
            row=0, column=2, padx=(0, 4), pady=0
        )
        ttk.Button(top, text=self._t("source_mod", default="原語mod"), command=lambda: _set_from_candidate("source")).grid(
            row=0, column=3, padx=(0, 4), pady=0
        )
        ttk.Button(top, text=self._t("browse_button", default="参照"), command=_browse_xml).grid(row=0, column=4, pady=0)
        top.columnconfigure(1, weight=1)

        editor = ttk.Frame(frm)
        editor.pack(fill="both", expand=True)
        txt_xml = tk.Text(editor, wrap="none", undo=True)
        sb_y = ttk.Scrollbar(editor, orient="vertical", command=txt_xml.yview)
        sb_x = ttk.Scrollbar(editor, orient="horizontal", command=txt_xml.xview)
        txt_xml.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)
        txt_xml.grid(row=0, column=0, sticky="nsew")
        sb_y.grid(row=0, column=1, sticky="ns")
        sb_x.grid(row=1, column=0, sticky="ew")
        editor.rowconfigure(0, weight=1)
        editor.columnconfigure(0, weight=1)

        ttk.Label(frm, textvariable=var_status).pack(fill="x", pady=(6, 0))

        def _load_xml() -> None:
            raw = var_path.get().strip()
            if not raw:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("project_xml_path_please_set", default="project.xmlのパスを指定してね！"), parent=dlg)
                return
            p = Path(raw).expanduser().resolve()
            if not p.exists():
                txt_xml.delete("1.0", "end")
                var_status.set(
                    f"{self._t('not_created', default='未作成')}: "
                    f"{p.name}{self._t('save_to_create', default='（保存で新規作成）')}"
                )
                return
            try:
                text = p.read_text(encoding="utf-8")
            except Exception:
                text = p.read_text(encoding="utf-8", errors="replace")
            txt_xml.delete("1.0", "end")
            txt_xml.insert("1.0", text)
            var_status.set(f"{self._t('load_status_prefix', default='読込:')} {p}")

        def _save_xml() -> None:
            raw = var_path.get().strip()
            if not raw:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("project_xml_path_please_set", default="project.xmlのパスを指定してね！"), parent=dlg)
                return
            p = Path(raw).expanduser().resolve()
            body = txt_xml.get("1.0", "end-1c")
            if not body.strip():
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("content_is_empty", default="内容が空です。"), parent=dlg)
                return
            parse_error = None
            try:
                ET.fromstring(body)
            except Exception as e:
                parse_error = e
            if parse_error is not None:
                ok = messagebox.askyesno(
                    self._t("confirm_msg", default="確認"),
                    f"{self._t('xml_save', default='XML解析エラーがあります。それでも保存しますか？')}\n{parse_error}",
                    parent=dlg,
                )
                if not ok:
                    return
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
            self._log(f"[project.xml] saved: {p}\n")
            var_status.set(f"{self._t('save_status_prefix', default='保存:')} {p}")

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text=self._t("read_button", default="読込"), command=_load_xml).pack(side="left")
        ttk.Button(btns, text=self._t("save_button", default="保存"), command=_save_xml).pack(side="left", padx=(6, 0))
        ttk.Button(btns, text=self._t("close_button", default="閉じる"), command=dlg.destroy).pack(side="right")

        candidate = self._project_xml_candidate_path("translated") or self._project_xml_candidate_path("source")
        if candidate is not None:
            var_path.set(str(candidate))
            _load_xml()

        dlg.bind("<Control-s>", lambda _e: _save_xml())
        dlg.bind("<F5>", lambda _e: _load_xml())
        dlg.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() // 2) - (dlg.winfo_width() // 2)
        py = self.winfo_rooty() + (self.winfo_height() // 2) - (dlg.winfo_height() // 2)
        dlg.geometry(f"+{max(px, 0)}+{max(py, 0)}")
        txt_xml.focus_set()

    @staticmethod
    def _next_available_mod_dir(mods_dir: Path, base_name: str) -> Path:
        name = str(base_name or "").strip()
        if not name:
            name = "NewTranslationMod"
        candidate = (mods_dir / name).resolve()
        if not candidate.exists():
            return candidate
        idx = 1
        while True:
            candidate = (mods_dir / f"{name}_{idx:02d}").resolve()
            if not candidate.exists():
                return candidate
            idx += 1

    def _sample_translation_template_dir() -> Path | None:
        root = (Path.cwd() / "others" / "samples").resolve()
        if not root.exists():
            fallback = (Path.cwd() / "resources").resolve()
            return fallback if fallback.exists() else None
        dirs = sorted([p for p in root.iterdir() if p.is_dir()], key=lambda x: x.name.lower())
        if dirs:
            return dirs[0]
        fallback = (Path.cwd() / "resources").resolve()
        return fallback if fallback.exists() else None

    @staticmethod
    def _read_source_about_metadata(source_mod_dir: Path) -> tuple[str, str]:
        about_path = (source_mod_dir / "about.xml").resolve()
        if not about_path.exists():
            return "", ""
        try:
            tree = ET.parse(str(about_path))
            root = tree.getroot()
        except Exception:
            return "", ""

        title = ""
        icon_name = ""
        title_candidates = (
            ".//title",
            ".//Title",
            ".//name",
            ".//Name",
            ".//mod_title",
            ".//ModTitle",
        )
        for xp in title_candidates:
            el = root.find(xp)
            if el is not None and str(el.text or "").strip():
                title = str(el.text or "").strip()
                break
        icon_candidates = (
            ".//PreviewIconFile",
            ".//preview_icon",
            ".//PreviewIcon",
            ".//icon",
            ".//Icon",
        )
        for xp in icon_candidates:
            el = root.find(xp)
            if el is not None and str(el.text or "").strip():
                icon_name = str(el.text or "").strip()
                break
        return title, icon_name

    @staticmethod
    def _copy_preview_icon_auto(dst_mod_dir: Path, source_mod_dir: Path | None) -> str:
        dst_icon = (dst_mod_dir / "preview_icon.png").resolve()
        if dst_icon.exists():
            return "skip(existing)"

        candidates: list[Path] = []
        if source_mod_dir and source_mod_dir.exists():
            about_title, about_icon = App._read_source_about_metadata(source_mod_dir)
            _ = about_title
            if about_icon:
                p = (source_mod_dir / about_icon).resolve()
                if p.exists():
                    candidates.append(p)
            p_default = (source_mod_dir / "preview_icon.png").resolve()
            if p_default.exists():
                candidates.append(p_default)

        sample_dir = App._sample_translation_template_dir()
        if sample_dir:
            p_sample = (sample_dir / "preview_icon.png").resolve()
            if p_sample.exists():
                candidates.append(p_sample)

        seen: set[str] = set()
        for p in candidates:
            k = str(p).lower()
            if k in seen:
                continue
            seen.add(k)
            try:
                shutil.copy2(p, dst_icon)
                return f"copied({p})"
            except Exception:
                continue
        return "not_found"

    @staticmethod
    def _write_default_project_xml(
        dst_mod_dir: Path,
        dd_root: Path,
        target_lang: str,
        source_mod_dir: Path | None,
    ) -> str:
        project_path = (dst_mod_dir / "project.xml").resolve()
        if project_path.exists():
            return "skip(existing)"

        about_title = ""
        if source_mod_dir and source_mod_dir.exists():
            about_title, _ = App._read_source_about_metadata(source_mod_dir)
        title_base = about_title or (source_mod_dir.name if source_mod_dir else dst_mod_dir.name)
        localized_suffix = self._t("japanese_localization_suffix", default="日本語化")
        if localized_suffix not in title_base:
            title_base = f"{title_base} {localized_suffix}"
        lang = str(target_lang or "").strip() or "japanese"
        mod_data_path = str((dd_root / "mods" / dst_mod_dir.name).resolve()).replace("\\", "/") + "/"

        root = ET.Element("project")
        ET.SubElement(root, "PreviewIconFile").text = "preview_icon.png"
        ET.SubElement(root, "ItemDescriptionShort").text = ""
        ET.SubElement(root, "ModDataPath").text = mod_data_path
        ET.SubElement(root, "Title").text = title_base
        ET.SubElement(root, "Language").text = lang
        ET.SubElement(root, "UpdateDetails").text = ""
        ET.SubElement(root, "Visibility").text = "private"
        ET.SubElement(root, "UploadMode").text = "dont_submit"
        ET.SubElement(root, "VersionMajor").text = "1"
        ET.SubElement(root, "VersionMinor").text = "0"
        ET.SubElement(root, "TargetBuild").text = "0"
        tags = ET.SubElement(root, "Tags")
        ET.SubElement(tags, "Tags").text = "Localization"
        ET.SubElement(tags, "Tags").text = str(lang).capitalize()
        ET.SubElement(root, "ItemDescription").text = ""

        tree = ET.ElementTree(root)
        tree.write(str(project_path), encoding="utf-8", xml_declaration=True)
        return f"created({project_path})"

    @staticmethod
    def _ensure_localization_structure(dst_mod_dir: Path) -> str:
        loc = (dst_mod_dir / "localization").resolve()
        if loc.exists():
            return "skip(existing)"
        loc.mkdir(parents=True, exist_ok=True)
        return f"created({loc})"

    @staticmethod
    def _copy_new_mod_minimal(src_mod_dir: Path, dst_mod_dir: Path) -> list[str]:
        logs: list[str] = []
        dst_mod_dir.mkdir(parents=True, exist_ok=True)

        copied_project = False
        src_project = (src_mod_dir / "project.xml").resolve()
        if src_project.exists() and src_project.is_file():
            shutil.copy2(src_project, (dst_mod_dir / "project.xml").resolve())
            copied_project = True
        logs.append(f"[deploy-mod] copy project.xml={'copied' if copied_project else 'skip(not_found)'}")

        copied_icon = False
        src_icon = (src_mod_dir / "preview_icon.png").resolve()
        if src_icon.exists() and src_icon.is_file():
            shutil.copy2(src_icon, (dst_mod_dir / "preview_icon.png").resolve())
            copied_icon = True
        logs.append(f"[deploy-mod] copy preview_icon.png={'copied' if copied_icon else 'skip(not_found)'}")

        src_loc = (src_mod_dir / "localization").resolve()
        dst_loc = (dst_mod_dir / "localization").resolve()
        copied_loc = 0
        skipped_loc2 = 0
        if src_loc.exists() and src_loc.is_dir():
            for src_file in src_loc.rglob("*"):
                if not src_file.is_file():
                    continue
                if src_file.suffix.lower() == ".loc2":
                    skipped_loc2 += 1
                    continue
                rel = src_file.relative_to(src_loc)
                dst_file = (dst_loc / rel).resolve()
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
                copied_loc += 1
            logs.append(
                f"[deploy-mod] copy localization=copied({copied_loc}), skipped_loc2({skipped_loc2})"
            )
        else:
            logs.append("[deploy-mod] copy localization=skip(not_found)")
        return logs

    @staticmethod
    def _find_language_by_id(root: LET._Element, lang_id: str) -> LET._Element | None:
        target = str(lang_id or "").strip().lower()
        for lang_el in root.xpath(".//language[@id]"):
            cur = str(lang_el.get("id") or "").strip().lower()
            if cur == target:
                return lang_el
        return None

    @staticmethod
    def _normalize_single_localization_xml_language(xml_path: Path, target_lang: str) -> str:
        tree = load_tree(str(xml_path))
        root = tree.getroot()
        langs_all = list(root.xpath(".//language[@id]"))
        if not langs_all:
            return "skip(no_language)"

        parent = langs_all[0].getparent()
        if parent is None:
            return "skip(no_parent)"
        sibling_langs = list(parent.xpath("./language[@id]"))
        if not sibling_langs:
            return "skip(no_sibling_language)"

        english_el = App._find_language_by_id(root, "english")
        schinese_el = App._find_language_by_id(root, "schinese")

        english_entries = list(iter_entries_with_id(english_el)) if english_el is not None else []
        schinese_entries = list(iter_entries_with_id(schinese_el)) if schinese_el is not None else []

        # Keep english as the base. If english has no entries, fall back to schinese.
        base_entries = english_entries if english_entries else schinese_entries
        if not base_entries:
            return "skip(no_entries)"

        schinese_map: dict[str, list[str]] = {}
        for entry in schinese_entries:
            sid = str(entry.get("id") or "").strip()
            if not sid:
                continue
            schinese_map.setdefault(sid, []).append(str(entry.text or ""))

        schinese_cursor: dict[str, int] = {}
        normalized_rows: list[tuple[str, str]] = []
        for entry in base_entries:
            sid = str(entry.get("id") or "").strip()
            if not sid:
                continue
            text = str(entry.text or "")
            if not text.strip():
                idx = schinese_cursor.get(sid, 0)
                sch_list = schinese_map.get(sid, [])
                if idx < len(sch_list):
                    sch_text = str(sch_list[idx] or "")
                    if sch_text.strip():
                        text = sch_text
                schinese_cursor[sid] = idx + 1
            normalized_rows.append((sid, text))

        for lang_el in sibling_langs:
            parent.remove(lang_el)

        lang_id = str(target_lang or "").strip() or "japanese"
        new_lang = LET.SubElement(parent, "language", id=lang_id)
        for sid, text in normalized_rows:
            entry_el = LET.SubElement(new_lang, "entry", id=sid)
            entry_el.text = LET.CDATA(text)

        write_tree(tree, str(xml_path))
        return f"ok(entries={len(normalized_rows)}, lang={lang_id})"

    def _normalize_localization_xmls_language(self, dst_mod_dir: Path, target_lang: str) -> list[str]:
        loc_dir = (dst_mod_dir / "localization").resolve()
        if not loc_dir.exists() or not loc_dir.is_dir():
            return ["[deploy-mod] normalize localization=skip(not_found)"]

        xml_files = [p for p in loc_dir.rglob("*.xml") if p.is_file()]
        if not xml_files:
            return ["[deploy-mod] normalize localization=skip(no_xml)"]

        ok = 0
        skipped = 0
        failed = 0
        logs: list[str] = []
        for p in xml_files:
            try:
                result = self._normalize_single_localization_xml_language(p, target_lang)
                if result.startswith("ok("):
                    ok += 1
                else:
                    skipped += 1
                logs.append(f"[deploy-mod] normalize {p.name}: {result}")
            except Exception as e:
                failed += 1
                logs.append(f"[deploy-mod] normalize {p.name}: error({e})")
        logs.append(
            f"[deploy-mod] normalize summary: total={len(xml_files)}, ok={ok}, skipped={skipped}, failed={failed}"
        )
        return logs

    def _bootstrap_translation_mod_structure(
        self,
        dst_mod_dir: Path,
        dd_root: Path,
        target_lang: str,
        source_mod_dir: Path | None,
    ) -> list[str]:
        logs: list[str] = []
        logs.append(f"[deploy-mod] bootstrap localization={self._ensure_localization_structure(dst_mod_dir)}")
        logs.append(
            f"[deploy-mod] bootstrap project.xml="
            f"{self._write_default_project_xml(dst_mod_dir, dd_root, target_lang, source_mod_dir)}"
        )
        logs.append(
            f"[deploy-mod] bootstrap preview_icon="
            f"{self._copy_preview_icon_auto(dst_mod_dir, source_mod_dir)}"
        )
        return logs

    def _open_deploy_translated_mod_dialog(self) -> None:
        dd_root = self.var_dd_root.get().strip()
        if not dd_root:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("set_first_preferences_dd_dir_please_set", default="先に環境設定でDDフォルダを指定してね！"))
            return
        dd_path = Path(dd_root).expanduser().resolve()
        if not dd_path.exists():
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                f"{self._t('dd_dir', default='DDフォルダが見つかりません:')}\n{dd_path}",
            )
            return

        default_src = self.var_translated_mod_dir.get().strip()
        default_name = Path(default_src).name if default_src else "NewTranslationMod"
        mods_dir = (dd_path / "mods").resolve()

        dlg = tk.Toplevel(self)
        dlg.title(self._t("create_button", default="新規作成"))
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)

        var_src = tk.StringVar(value=default_src)
        var_name = tk.StringVar(value=default_name)
        var_create_lang = tk.StringVar(value=self.var_target_lang.get().strip() or "japanese")
        var_open_mods = tk.BooleanVar(
            value=bool(self._settings.get("deploy_open_mods_after_copy", True))
        )
        var_auto_load = tk.BooleanVar(
            value=bool(self._settings.get("deploy_auto_load_editor_after_create", True))
        )
        pad = 8
        frm = ttk.Frame(dlg)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        ttk.Label(
            frm,
            text=f"{self._t('deploy_dest_label_prefix', default='配置先:')} {mods_dir}",
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        ttk.Label(frm, text=self._t("deploy_source_translated_mod_dir", default="配置元（翻訳modフォルダ）")).grid(row=1, column=0, sticky="w", padx=pad, pady=pad)
        ent_src = ttk.Entry(frm, textvariable=var_src, width=64)
        ent_src.grid(row=2, column=0, columnspan=2, sticky="ew", padx=pad, pady=pad)
        ttk.Button(
            frm,
            text=self._t("browse_button", default="参照"),
            command=lambda: self._ask_directory_on_dialog(dlg, self._t("deploy_translated_mod_dir_select", default="配置する翻訳modフォルダを選択"), var_src),
        ).grid(row=2, column=2, padx=pad, pady=pad)

        ttk.Label(frm, text=self._t("deploy_dest_dir_mods", default="配置先フォルダ名（mods配下）")).grid(row=3, column=0, sticky="w", padx=pad, pady=pad)
        ent_name = ttk.Entry(frm, textvariable=var_name, width=40)
        ent_name.grid(row=4, column=0, columnspan=2, sticky="ew", padx=pad, pady=pad)
        ttk.Label(frm, text=self._t("01", default="同名がある場合は _01 形式で自動リネーム")).grid(
            row=5, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad)
        )
        ttk.Label(frm, text=self._t("language", default="作成言語")).grid(row=6, column=0, sticky="w", padx=pad, pady=(0, 2))
        cmb_lang = ttk.Combobox(
            frm,
            textvariable=var_create_lang,
            values=[
                "japanese",
                "english",
                "schinese",
                "tchinese",
                "koreana",
                "french",
                "german",
                "spanish",
                "russian",
                "brazilian",
                "polish",
            ],
            state="normal",
            width=20,
        )
        cmb_lang.grid(row=7, column=0, sticky="w", padx=pad, pady=(0, pad))
        ttk.Checkbutton(
            frm,
            text=self._t("open_dd_mods_after_create", default="配置後に DD/mods を開く"),
            variable=var_open_mods,
        ).grid(row=8, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        ttk.Checkbutton(
            frm,
            text=self._t("auto_load_in_translate_editor_after_create", default="作成後にこのアプリのtranslateEditorへ自動読込"),
            variable=var_auto_load,
        ).grid(row=9, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        frm.columnconfigure(0, weight=1)
        frm.columnconfigure(1, weight=1)

        def _run_deploy() -> None:
            src_raw = var_src.get().strip()
            name_raw = var_name.get().strip()
            if not src_raw:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("deploy_source_dir_please_set", default="配置元フォルダを指定してね！"), parent=dlg)
                return
            src = Path(src_raw).expanduser().resolve()
            if not src.exists() or not src.is_dir():
                messagebox.showerror(
                    self._t("error_msg", default="エラー"),
                    f"{self._t('deploy_source_dir', default='配置元フォルダが見つかりません:')}\n{src}",
                    parent=dlg,
                )
                return
            if not name_raw:
                name_raw = src.name
            for ch in '\\/:*?"<>|':
                name_raw = name_raw.replace(ch, "_")
            if not name_raw.strip():
                name_raw = "NewTranslationMod"
            mods_dir.mkdir(parents=True, exist_ok=True)
            dst = self._next_available_mod_dir(mods_dir, name_raw)
            create_lang = var_create_lang.get().strip() or "japanese"
            open_mods_after = bool(var_open_mods.get())
            auto_load_after = bool(var_auto_load.get())
            self._settings["deploy_open_mods_after_copy"] = open_mods_after
            self._settings["deploy_auto_load_editor_after_create"] = auto_load_after
            self._settings["deploy_create_lang"] = create_lang
            self._save_settings()
            source_mod_raw = self.var_source_mod_dir.get().strip()
            source_mod = Path(source_mod_raw).expanduser().resolve() if source_mod_raw else None
            if source_mod is not None and not source_mod.exists():
                source_mod = None
            target_lang = create_lang
            self.var_target_lang.set(target_lang)

            def task(progress_cb=None):
                _ = progress_cb
                self._ui_queue.put(("log", "\n[deploy-mod] start\n"))
                self._ui_queue.put(("log", f"[deploy-mod] src={src}\n"))
                self._ui_queue.put(("log", f"[deploy-mod] dst={dst}\n"))
                self._ui_queue.put(("log", f"[deploy-mod] create_lang={target_lang}\n"))
                for line in self._copy_new_mod_minimal(src, dst):
                    self._ui_queue.put(("log", f"{line}\n"))
                for line in self._normalize_localization_xmls_language(dst, target_lang):
                    self._ui_queue.put(("log", f"{line}\n"))
                for line in self._bootstrap_translation_mod_structure(
                    dst_mod_dir=dst,
                    dd_root=dd_path,
                    target_lang=target_lang,
                    source_mod_dir=source_mod,
                ):
                    self._ui_queue.put(("log", f"{line}\n"))
                if auto_load_after:
                    self._ui_queue.put(
                        (
                            "deploy_autoload_workspace",
                            str(dst),
                            str(source_mod) if source_mod is not None else "",
                        )
                    )
                if open_mods_after:
                    self._ui_queue.put(("deploy_open_mods", str(mods_dir)))
                self._ui_queue.put(("log", "[deploy-mod] done\n\n"))

            was_running = self._worker_running
            self._run_in_worker(task)
            if (not was_running) and self._worker_running:
                self._record_recent_path("dd_root", str(dd_path))
                self._record_recent_path("translated_mod", str(src))
                dlg.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=10, column=0, columnspan=3, sticky="ew")
        ttk.Button(btns, text=self._t("cancel_button", default="キャンセル"), command=dlg.destroy).pack(side="right")
        ttk.Button(btns, text=self._t("deploy_button", default="配置"), command=_run_deploy).pack(side="right", padx=(0, 6))
        ent_name.bind("<Return>", lambda _e: _run_deploy())

        dlg.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() // 2) - (dlg.winfo_width() // 2)
        py = self.winfo_rooty() + (self.winfo_height() // 2) - (dlg.winfo_height() // 2)
        dlg.geometry(f"+{max(px, 0)}+{max(py, 0)}")
        ent_src.focus_set()

    def _upsert_current_mod_pair_cache(self) -> None:
        translated_mod_dir = self.var_translated_mod_dir.get().strip()
        source_mod_dir = self.var_source_mod_dir.get().strip()
        if not translated_mod_dir or not source_mod_dir:
            return
        key = self._mod_pair_cache_key(translated_mod_dir, source_mod_dir)
        title = self._read_project_title_from_mod(source_mod_dir)
        if not title:
            title = Path(source_mod_dir).name
        new_item = {
            "key": key,
            "title": title,
            "translated_mod_dir": translated_mod_dir,
            "source_mod_dir": source_mod_dir,
            "loc2_prefix": self._sanitize_loc2_prefix(self.var_loc2_prefix.get()),
        }
        items = [x for x in self._mod_pair_cache if str(x.get("key", "")) != key]
        items.insert(0, new_item)
        self._mod_pair_cache = items[: self._MOD_PAIR_CACHE_MAX_ITEMS]
        self._save_mod_pair_cache_to_storage()
        self._refresh_mod_pair_cache_widget()

    def _apply_selected_mod_cache(self, _event=None) -> None:
        label = self.var_mod_cache_selected.get().strip()
        if not label:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("mod_cache_is_empty", default="modキャッシュが空です。"))
            return
        idx = self._mod_cache_label_to_index.get(label)
        if idx is None or idx < 0 or idx >= len(self._mod_pair_cache):
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("selected_mod_cache_not_found", default="選択したmodキャッシュが見つかりません。"))
            return
        item = self._mod_pair_cache[idx]
        self._apply_mod_cache_item(item)

    @staticmethod
    def _extract_language_ids(xml_path: str) -> list[str]:
        tree = load_tree(xml_path)
        root = tree.getroot()
        langs: list[str] = []
        for lang_el in root.xpath(".//language[@id]"):
            lang_id = str(lang_el.get("id") or "").strip()
            if lang_id and lang_id not in langs:
                langs.append(lang_id)
        return langs

    @staticmethod
    def _language_candidates(lang_id: str, available: list[str]) -> list[str]:
        base = (lang_id or "").strip()
        out: list[str] = []
        if base:
            out.append(base)
        aliases: dict[str, list[str]] = {
            "english": ["en"],
            "en": ["english"],
            "japanese": ["ja", "jp"],
            "ja": ["japanese", "jp"],
            "jp": ["japanese", "ja"],
        }
        for a in aliases.get(base.lower(), []):
            if a not in out:
                out.append(a)
        for lang in available:
            if lang not in out:
                out.append(lang)
        return out

    def _apply_translate_editor_xml_files(self, target_xml: Path, source_xml: Path) -> bool:
        if not target_xml.exists() or not source_xml.exists():
            return False

        self.var_target_file.set(str(target_xml))
        self.var_source_file.set(str(source_xml))

        target_langs = self._extract_language_ids(str(target_xml))
        source_langs = self._extract_language_ids(str(source_xml))

        self.cmb_te_target_lang.configure(values=target_langs)
        self.cmb_te_source_lang.configure(values=source_langs)

        cur_t = self.var_target_lang.get().strip()
        cur_s = self.var_source_lang.get().strip()
        if target_langs and cur_t not in target_langs:
            self.var_target_lang.set(target_langs[0])
        if source_langs and cur_s not in source_langs:
            self.var_source_lang.set(source_langs[0])
        return True

    def _sync_translate_editor_selected_xml(self) -> bool:
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()

        if translated_mod and source_mod:
            common_name = self.var_te_xml_name.get().strip()
            if common_name:
                target_xml = Path(translated_mod) / "localization" / common_name
                source_xml = Path(source_mod) / "localization" / common_name
                if self._apply_translate_editor_xml_files(target_xml, source_xml):
                    return True

            target_name = self.var_te_target_xml_name.get().strip()
            source_name = self.var_te_source_xml_name.get().strip()
            if target_name and source_name:
                target_xml = Path(translated_mod) / "localization" / target_name
                source_xml = Path(source_mod) / "localization" / source_name
                if self._apply_translate_editor_xml_files(target_xml, source_xml):
                    return True

        target_file = self.var_target_file.get().strip()
        source_file = self.var_source_file.get().strip()
        if target_file and source_file:
            return self._apply_translate_editor_xml_files(
                Path(target_file),
                Path(source_file),
            )
        return False

    def _load_translate_editor_folders(self, confirm_unsaved: bool = True):
        if confirm_unsaved and not self._confirm_editor_unsaved_changes(discard_on_continue=True):
            return
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()

        try:
            _, tgt_xmls = validate_localization_xml_dir(
                translated_mod,
                self._t("translated_mod_dir", default="翻訳modフォルダ"),
            )
            _, src_xmls = validate_localization_xml_dir(
                source_mod,
                self._t("source_mod_dir", default="元modフォルダ"),
            )
        except ValueError as e:
            self.var_te_folder_status.set(self._t("load_failed_status", default="読込失敗:"))
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                localize_validation_error(e, self._t),
            )
            return

        tgt_names = sorted(p.name for p in tgt_xmls)
        src_names = sorted(p.name for p in src_xmls)
        common = sorted(set(tgt_names) & set(src_names))
        all_xml_names = sorted(set(tgt_names) | set(src_names))

        self._record_recent_path("translated_mod", translated_mod)
        self._record_recent_path("source_mod", source_mod)
        self._sync_rules_file_for_translated_mod()
        dd_root = self.var_dd_root.get().strip()
        if dd_root:
            self._record_recent_path("dd_root", dd_root)

        self._te_target_xml_all = tgt_names
        self._te_source_xml_all = src_names
        self.cmb_te_target_xml.configure(values=tgt_names)
        self.cmb_te_source_xml.configure(values=src_names)

        self._te_xml_all = list(all_xml_names)

        if self.var_te_target_xml_name.get().strip() not in tgt_names:
            if common:
                self.var_te_target_xml_name.set(common[0])
            else:
                self.var_te_target_xml_name.set(tgt_names[0] if tgt_names else "")
        if self.var_te_source_xml_name.get().strip() not in src_names:
            if common and self.var_te_target_xml_name.get().strip() in common:
                self.var_te_source_xml_name.set(self.var_te_target_xml_name.get().strip())
            else:
                self.var_te_source_xml_name.set(src_names[0] if src_names else "")

        if not self._sync_translate_editor_selected_xml():
            self.var_te_folder_status.set(self._t("load_failed_status", default="読込失敗:"))
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("xml_select_failed", default="XML選択の反映に失敗しました。"))
            return

        self.var_te_folder_status.set(
            self._t(
                "translate_editor_folder_load_ok_status",
                default="OK: target {target_count}件 / source {source_count}件 / 全XML対象 {all_xml_count}件",
            ).format(
                target_count=len(tgt_names),
                source_count=len(src_names),
                all_xml_count=len(all_xml_names),
            )
        )
        self._te_loaded_translated_mod = str(Path(translated_mod).resolve()) if translated_mod else ""
        self._te_loaded_source_mod = str(Path(source_mod).resolve()) if source_mod else ""
        self._upsert_current_mod_pair_cache()
        self._refresh_term_hits()
        self._log(
            f"[translateEditor] folder load OK: target_xml={len(tgt_names)}, "
            f"source_xml={len(src_names)}, all_xml={len(all_xml_names)}, common_xml={len(common)}, "
            f"selected_target={self.var_te_target_xml_name.get()}, "
            f"selected_source={self.var_te_source_xml_name.get()}\n"
        )

    def _te_use_all_xml(self) -> bool:
        mode = self.var_te_xml_mode.get().strip().lower()
        if mode not in ("all", "individual"):
            mode = "all" if bool(self.var_te_auto_all_xml.get()) else "individual"
        use_all = mode == "all"
        self.var_te_xml_mode.set("all" if use_all else "individual")
        self.var_te_auto_all_xml.set(use_all)
        return use_all

    def _refresh_te_xml_mode_widgets(self) -> None:
        use_all = self._te_use_all_xml()
        state = "disabled" if use_all else "readonly"
        if hasattr(self, "cmb_te_target_xml"):
            self.cmb_te_target_xml.configure(state=state)
        if hasattr(self, "cmb_te_source_xml"):
            self.cmb_te_source_xml.configure(state=state)
        if hasattr(self, "btn_editor_load"):
            self.btn_editor_load.configure(
                text=self._t(
                    "target_load_all",
                    default="全XML読込",
                )
                if use_all
                else self._t("target_load", default="ターゲット読込")
            )

    def _on_te_xml_mode_changed(self) -> None:
        self._refresh_te_xml_mode_widgets()
        self._save_settings()
        self._sync_translate_editor_selected_xml()

    def _on_te_auto_all_xml_toggled(self) -> None:
        # Legacy compatibility entry point.
        self.var_te_xml_mode.set("all" if bool(self.var_te_auto_all_xml.get()) else "individual")
        self._on_te_xml_mode_changed()

    def _get_active_te_xml_pairs(self) -> list[tuple[str, str, str]]:
        if self._te_use_all_xml() and self._te_xml_all:
            target_names = list(self._te_target_xml_all)
            source_names = list(self._te_source_xml_all)
            source_set = set(source_names)
            target_set = set(target_names)
            pair_map = self._load_te_file_pair_map()
            pairs: list[tuple[str, str, str]] = []
            used_source_names: set[str] = set()

            for target_name in target_names:
                source_name = pair_map.get(target_name, target_name)
                label = target_name if source_name == target_name else f"{source_name} -> {target_name}"
                pairs.append((label, source_name, target_name))
                used_source_names.add(source_name)

            for source_name in source_names:
                if source_name in used_source_names or source_name in target_set:
                    continue
                pairs.append((source_name, source_name, source_name))
            return pairs

        target_name = self.var_te_target_xml_name.get().strip()
        source_name = self.var_te_source_xml_name.get().strip()
        if target_name and source_name:
            label = target_name if target_name == source_name else f"{source_name} -> {target_name}"
            return [(label, source_name, target_name)]
        return []

    def _get_selected_te_xml_names(self) -> list[str]:
        pairs = self._get_active_te_xml_pairs()
        names: list[str] = []
        for _, src_name, tgt_name in pairs:
            if src_name == tgt_name:
                names.append(src_name)
        return names

    def _on_te_individual_xml_selected(self, _event=None) -> None:
        self._sync_translate_editor_selected_xml()
