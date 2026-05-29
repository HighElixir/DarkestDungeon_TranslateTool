from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class DetachedWindowsMixin:
    """Window lifecycle helpers for detached tool panels."""

    def _build_rules_scope_tabs(self, parent: ttk.Frame, owner: str, pad: int) -> None:
        box = ttk.LabelFrame(parent, text=self._t("rules_scope", default="ルール種別"))
        box.pack(fill="x", pady=(0, 8))
        nb = ttk.Notebook(box)
        tab_mod = ttk.Frame(nb)
        tab_generic = ttk.Frame(nb)
        nb.add(tab_mod, text=self._t("mod_specific", default="mod固有"))
        nb.add(tab_generic, text=self._t("generic", default="汎用"))
        ttk.Label(tab_mod, text=self._t("translated_mod_terminology_json", default="翻訳mod/terminology.json を使用")).pack(anchor="w", padx=pad, pady=pad)
        ttk.Label(tab_generic, text=self._t("translate_rules_json_path", default="translate_rules.json（任意パス）を使用")).pack(
            anchor="w", padx=pad, pady=pad
        )
        nb.pack(fill="x", padx=pad, pady=pad)
        if owner == "apply":
            self.nb_rule_scope_apply = nb
            nb.bind("<<NotebookTabChanged>>", lambda e: self._on_rules_scope_tab_changed("apply", e))
        else:
            self.nb_rule_scope_edit = nb
            nb.bind("<<NotebookTabChanged>>", lambda e: self._on_rules_scope_tab_changed("edit", e))

    def _build_rule_edit_window_panel(self, parent: ttk.Frame, pad: int) -> None:
        self._build_rules_scope_tabs(parent, owner="edit", pad=pad)
        rule_box = ttk.LabelFrame(parent, text=self._t("rules_edit", default="ルール編集"))
        rule_box.pack(fill="both", expand=True)
        ttk.Label(rule_box, text=self._t("term_json", default="用語JSON")).grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_rules_file = ttk.Entry(rule_box, textvariable=self.var_rules_file)
        self.ent_rules_file.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_rules_file = ttk.Button(rule_box, text=self._t("browse_button", default="参照"), command=self._browse_rules_file)
        self.btn_rules_file.grid(row=0, column=2, padx=pad, pady=pad)
        self.btn_term_init = ttk.Button(rule_box, text=self._t("json_create_load", default="JSON作成/読込"), command=self.run_term_json_init)
        self.btn_term_init.grid(row=0, column=3, padx=pad, pady=pad)
        self.btn_rules_open = ttk.Button(rule_box, text=self._t("json_open", default="JSONを開く"), command=self._open_rules_file_in_editor)
        self.btn_rules_open.grid(row=0, column=4, padx=pad, pady=pad)
        self.cmb_hist_rules_file = ttk.Combobox(rule_box, values=[], state="readonly", width=28)
        self.cmb_hist_rules_file.grid(row=0, column=5, padx=pad, pady=pad, sticky="ew")
        self._path_history.bind_combobox(
            key="rules_file",
            combobox=self.cmb_hist_rules_file,
            var=self.var_rules_file,
            on_selected=lambda v: self._set_path_with_history("rules_file", self.var_rules_file, v),
        )

        ttk.Label(rule_box, text=self._t("term_search", default="用語検索")).grid(row=1, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_term_search = ttk.Entry(rule_box, textvariable=self.var_term_search)
        self.ent_term_search.grid(row=1, column=1, columnspan=3, sticky="ew", padx=pad, pady=pad)
        self.var_term_search.trace_add("write", lambda *_: self._refresh_term_hits())
        self.cmb_term_hits = ttk.Combobox(
            rule_box,
            textvariable=self.var_term_selected,
            values=[],
            state="readonly",
            width=42,
        )
        self.cmb_term_hits.grid(row=1, column=4, sticky="ew", padx=pad, pady=pad)
        self.cmb_term_hits.bind("<<ComboboxSelected>>", self._on_term_hit_selected)
        ttk.Label(rule_box, textvariable=self.var_term_status).grid(
            row=1, column=5, sticky="w", padx=pad, pady=pad
        )

        ttk.Label(rule_box, text=self._t("source", default="原語")).grid(row=2, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_term_source = ttk.Entry(rule_box, textvariable=self.var_term_source)
        self.ent_term_source.grid(row=2, column=1, columnspan=2, sticky="ew", padx=pad, pady=pad)
        ttk.Label(rule_box, text=self._t("translated_term", default="訳語")).grid(row=2, column=3, sticky="w", padx=pad, pady=pad)
        self.ent_term_target = ttk.Entry(rule_box, textvariable=self.var_term_target)
        self.ent_term_target.grid(row=2, column=4, sticky="ew", padx=pad, pady=pad)
        self.chk_term_ignore_case = ttk.Checkbutton(
            rule_box, text=self._t("ignore_case", default="ignore_case"), variable=self.var_term_ignore_case
        )
        self.chk_term_ignore_case.grid(row=2, column=5, sticky="w", padx=pad, pady=pad)
        self.btn_term_upsert = ttk.Button(rule_box, text=self._t("translated_mod_term_add_update", default="翻訳mod用語に追加/更新"), command=self.run_term_upsert)
        self.btn_term_upsert.grid(row=3, column=0, columnspan=3, sticky="ew", padx=pad, pady=pad)
        self.btn_term_upsert_generic = ttk.Button(
            rule_box,
            text=self._t("generic_rules_add_update", default="汎用置換ルールに追加/更新"),
            command=self.run_term_upsert_generic,
        )
        self.btn_term_upsert_generic.grid(row=3, column=3, columnspan=3, sticky="ew", padx=pad, pady=pad)

        rule_box.columnconfigure(1, weight=1)
        rule_box.columnconfigure(2, weight=1)
        rule_box.columnconfigure(4, weight=1)
        rule_box.columnconfigure(5, weight=1)

    def _build_rule_apply_window_panel(self, parent: ttk.Frame, pad: int) -> None:
        self._build_rules_scope_tabs(parent, owner="apply", pad=pad)
        box = ttk.LabelFrame(parent, text=self._t("bulk_replace_run", default="一括置換実行"))
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=self._t("term_json", default="用語JSON")).grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_rules_apply_file = ttk.Entry(box, textvariable=self.var_rules_file)
        self.ent_rules_apply_file.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_rules_apply_file = ttk.Button(box, text=self._t("browse_button", default="参照"), command=self._browse_rules_file)
        self.btn_rules_apply_file.grid(row=0, column=2, padx=pad, pady=pad)
        self.btn_rules_apply_open = ttk.Button(box, text=self._t("json_open", default="JSONを開く"), command=self._open_rules_file_in_editor)
        self.btn_rules_apply_open.grid(row=0, column=3, padx=pad, pady=pad)
        self.cmb_hist_rules_apply_file = ttk.Combobox(box, values=[], state="readonly", width=28)
        self.cmb_hist_rules_apply_file.grid(row=0, column=4, padx=pad, pady=pad, sticky="ew")
        self._path_history.bind_combobox(
            key="rules_file",
            combobox=self.cmb_hist_rules_apply_file,
            var=self.var_rules_file,
            on_selected=lambda v: self._set_path_with_history("rules_file", self.var_rules_file, v),
        )
        self.btn_rule_preview = ttk.Button(box, text=self._t("preview", default="プレビュー"), command=self.run_rule_preview)
        self.btn_rule_preview.grid(row=1, column=0, columnspan=2, padx=pad, pady=pad, sticky="ew")
        self.btn_rule_apply = ttk.Button(box, text=self._t("apply_replace", default="置換適用"), command=self.run_rule_apply)
        self.btn_rule_apply.grid(row=1, column=2, columnspan=2, padx=pad, pady=pad, sticky="ew")
        box.columnconfigure(1, weight=1)
        box.columnconfigure(4, weight=1)

    def _build_poc_window_panel(self, parent: ttk.Frame, pad: int) -> None:
        poc_box = ttk.LabelFrame(parent, text=self._t("poc_compare_list", default="PoC比較一覧（本体統合）"))
        poc_box.pack(fill="both", expand=True)
        poc_ctl = ttk.Frame(poc_box)
        poc_ctl.pack(fill="x", padx=pad, pady=(pad, 0))
        ttk.Label(poc_ctl, text=self._t("filter", default="filter")).pack(side="left")
        self.ent_poc_filter = ttk.Entry(poc_ctl, textvariable=self.var_poc_filter, width=28)
        self.ent_poc_filter.pack(side="left", fill="x", expand=True, padx=(6, 6))
        self.var_poc_filter.trace_add("write", lambda *_: self._refresh_poc_compare_preview())
        ttk.Label(poc_ctl, text=self._t("view", default="view")).pack(side="left")
        self.ent_poc_view_limit = ttk.Entry(poc_ctl, textvariable=self.var_poc_view_limit, width=8)
        self.ent_poc_view_limit.pack(side="left", padx=(4, 8))
        ttk.Label(poc_ctl, text=self._t("bench_rows", default="bench rows")).pack(side="left")
        self.ent_poc_bench_rows = ttk.Entry(poc_ctl, textvariable=self.var_poc_bench_rows, width=10)
        self.ent_poc_bench_rows.pack(side="left", padx=(4, 8))
        self.btn_poc_load = ttk.Button(
            poc_ctl,
            text=self._t("poc_compare_load", default="PoC比較読込"),
            command=self.run_poc_load_compare,
        )
        self.btn_poc_load.pack(side="left")
        self.btn_poc_bench = ttk.Button(
            poc_ctl,
            text=self._t("10_row", default="10万行ベンチ"),
            command=self.run_poc_compare_benchmark,
        )
        self.btn_poc_bench.pack(side="left", padx=(6, 0))

        ttk.Label(poc_box, textvariable=self.var_poc_status).pack(anchor="w", padx=pad, pady=(6, 0))
        self.tv_poc_compare = ttk.Treeview(
            poc_box,
            columns=("file", "id", "src", "tgt", "status"),
            show="headings",
            height=8,
        )
        self.tv_poc_compare.heading("file", text=self._t("file", default="file"))
        self.tv_poc_compare.heading("id", text=self._t("id_id_x", default="id#idx"))
        self.tv_poc_compare.heading("src", text=self._t("source_2", default="source"))
        self.tv_poc_compare.heading("tgt", text=self._t("target", default="target"))
        self.tv_poc_compare.heading("status", text=self._t("status", default="status"))
        self.tv_poc_compare.column("file", width=180, stretch=False)
        self.tv_poc_compare.column("id", width=220, stretch=False)
        self.tv_poc_compare.column("src", width=340, stretch=True)
        self.tv_poc_compare.column("tgt", width=340, stretch=True)
        self.tv_poc_compare.column("status", width=120, stretch=False)
        self.tv_poc_compare.pack(fill="both", expand=True, padx=pad, pady=pad)

    def _ensure_rule_edit_window(self) -> None:
        if not hasattr(self, "rule_edit_window") or not self.rule_edit_window.winfo_exists():
            self.rule_edit_window = tk.Toplevel(self)
            self.rule_edit_window.title(self._t("rules_edit", default="ルール編集"))
            self.rule_edit_window.geometry("1240x360")
            self.rule_edit_window.minsize(980, 300)
            self.rule_edit_window.protocol("WM_DELETE_WINDOW", self.rule_edit_window.withdraw)
            host = ttk.Frame(self.rule_edit_window)
            host.pack(fill="both", expand=True, padx=12, pady=12)
            self._build_rule_edit_window_panel(host, pad=8)
            self._sync_rules_scope_tabs()

    def _open_rule_edit_window(self) -> None:
        self._ensure_rule_edit_window()
        self.rule_edit_window.deiconify()
        self.rule_edit_window.lift()
        self.rule_edit_window.focus_force()
        self._set_rules_scope(self._rules_scope_edit, sync_tabs=True)

    def _ensure_rule_apply_window(self) -> None:
        if not hasattr(self, "rule_apply_window") or not self.rule_apply_window.winfo_exists():
            self.rule_apply_window = tk.Toplevel(self)
            self.rule_apply_window.title(self._t("bulk_replace_run", default="一括置換実行"))
            self.rule_apply_window.geometry("1180x260")
            self.rule_apply_window.minsize(920, 220)
            self.rule_apply_window.protocol("WM_DELETE_WINDOW", self.rule_apply_window.withdraw)
            host = ttk.Frame(self.rule_apply_window)
            host.pack(fill="both", expand=True, padx=12, pady=12)
            self._build_rule_apply_window_panel(host, pad=8)
            self._sync_rules_scope_tabs()

    def _open_rule_apply_window(self) -> None:
        self._ensure_rule_apply_window()
        self.rule_apply_window.deiconify()
        self.rule_apply_window.lift()
        self.rule_apply_window.focus_force()
        self._set_rules_scope(self._rules_scope_apply, sync_tabs=True)

    def _ensure_poc_window(self) -> None:
        if not hasattr(self, "poc_window") or not self.poc_window.winfo_exists():
            self.poc_window = tk.Toplevel(self)
            self.poc_window.title(self._t("poc_compare", default="PoC比較"))
            self.poc_window.geometry("1280x520")
            self.poc_window.minsize(980, 360)
            self.poc_window.protocol("WM_DELETE_WINDOW", self.poc_window.withdraw)
            poc_host = ttk.Frame(self.poc_window)
            poc_host.pack(fill="both", expand=True, padx=12, pady=12)
            self._build_poc_window_panel(poc_host, pad=8)

    def _open_poc_window(self) -> None:
        self._ensure_poc_window()
        self.poc_window.deiconify()
        self.poc_window.lift()
        self.poc_window.focus_force()
        self._refresh_poc_compare_preview()

    def _ensure_memory_window(self) -> None:
        if not hasattr(self, "memory_window") or not self.memory_window.winfo_exists():
            self.memory_window = tk.Toplevel(self)
            self.memory_window.title(self._t("tsv_tmx", default="TSV/TMX"))
            self.memory_window.geometry("1180x640")
            self.memory_window.minsize(940, 520)
            self.memory_window.protocol("WM_DELETE_WINDOW", self.memory_window.withdraw)
            memory_host = ttk.Frame(self.memory_window)
            memory_host.pack(fill="both", expand=True, padx=12, pady=12)
            self._build_memory_tab(memory_host, pad=8)

    def _open_memory_window(self) -> None:
        self._ensure_memory_window()
        self.memory_window.deiconify()
        self.memory_window.lift()
        self.memory_window.focus_force()

    def _ensure_preferences_window(self) -> None:
        if not hasattr(self, "preferences_window") or not self.preferences_window.winfo_exists():
            self.preferences_window = tk.Toplevel(self)
            self.preferences_window.title(self._t("preferences", default="環境設定"))
            self.preferences_window.geometry("1080x640")
            self.preferences_window.minsize(860, 520)
            self.preferences_window.protocol("WM_DELETE_WINDOW", self.preferences_window.withdraw)
            pref_host = ttk.Frame(self.preferences_window)
            pref_host.pack(fill="both", expand=True, padx=12, pady=12)
            self._build_options_tab(pref_host, pad=8)

    def _open_preferences_window(self) -> None:
        self._ensure_preferences_window()
        self.preferences_window.deiconify()
        self.preferences_window.lift()
        self.preferences_window.focus_force()
