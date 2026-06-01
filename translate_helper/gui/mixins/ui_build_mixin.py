
import tkinter as tk
from tkinter import messagebox, ttk

from ..autocomplete import AutocompleteEntry, build_editor_filter_suggestions
from ..dnd import DND_AVAILABLE, DropBinding, bind_path_drops

class UiBuildMixin:
    """UI construction (_build_*) and DnD setup methods."""

    def _dnd_bind_if_available(self):
        if not DND_AVAILABLE:
            self._log(
                self._t(
                    "dnd_unavailable_log",
                    default="DnD: tkinterdnd2 が見つからないので無効\n",
                )
            )
            return
        bindings = [
            DropBinding(self.ent_target, self.var_target_file.set, "file"),
            DropBinding(self.ent_source, self.var_source_file.set, "file"),
            DropBinding(self.ent_out, self.var_out_file.set, "file"),
            DropBinding(self.ent_keys, self.var_out_keys.set, "file"),
            DropBinding(self.ent_report, self.var_report_file.set, "file"),
            DropBinding(
                self.ent_rules_file,
                lambda v: self._set_path_with_history("rules_file", self.var_rules_file, v),
                "file",
            ),
            DropBinding(
                self.ent_dd_root,
                lambda v: self._set_path_with_history("dd_root", self.var_dd_root, v),
                "dir",
            ),
            DropBinding(
                self.ent_storage_root,
                self.var_storage_root.set,
                "dir",
            ),
            DropBinding(
                self.ent_translated_mod,
                lambda v: self._set_path_with_history("translated_mod", self.var_translated_mod_dir, v),
                "dir",
            ),
            DropBinding(
                self.ent_source_mod,
                lambda v: self._set_path_with_history("source_mod", self.var_source_mod_dir, v),
                "dir",
            ),
            DropBinding(
                self.ent_mem_translated_mod,
                lambda v: self._set_path_with_history(
                    "memory_translated_mod", self.var_mem_translated_mod_dir, v
                ),
                "dir",
            ),
            DropBinding(
                self.ent_mem_source_mod,
                lambda v: self._set_path_with_history(
                    "memory_source_mod", self.var_mem_source_mod_dir, v
                ),
                "dir",
            ),
            DropBinding(self.ent_mem_out, self.var_mem_out_file.set, "file"),
        ]
        bind_path_drops(bindings)
        self._log(
            self._t(
                "dnd_enabled_log",
                default="DnD: 有効（各パス入力欄にドロップ可能）\n",
            )
        )

    def _build_xml_tool_tab(self, parent: ttk.Frame, pad: int):
        file_box = ttk.LabelFrame(parent, text=self._t("file_dnd", default="ファイル指定（DnD対応）"))
        file_box.pack(fill="x", pady=(0, 10))

        ttk.Label(file_box, text=self._t("target_file_2", default="target_file")).grid(
            row=0, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_target = ttk.Entry(file_box, textvariable=self.var_target_file)
        self.ent_target.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_target = ttk.Button(file_box, text=self._t("browse_button", default="参照"), command=self._browse_target)
        self.btn_target.grid(row=0, column=2, padx=pad, pady=pad)

        ttk.Label(file_box, text=self._t("source_file", default="source_file")).grid(
            row=1, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_source = ttk.Entry(file_box, textvariable=self.var_source_file)
        self.ent_source.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_source = ttk.Button(file_box, text=self._t("browse_button", default="参照"), command=self._browse_source)
        self.btn_source.grid(row=1, column=2, padx=pad, pady=pad)

        ttk.Label(file_box, text=self._t("target_lang", default="target_lang")).grid(
            row=2, column=0, sticky="w", padx=pad, pady=pad
        )
        ttk.Entry(file_box, textvariable=self.var_target_lang, width=18).grid(
            row=2, column=1, sticky="w", padx=pad, pady=pad
        )

        ttk.Label(file_box, text=self._t("source_lang", default="source_lang")).grid(
            row=2, column=1, sticky="w", padx=(220, 0), pady=pad
        )
        ttk.Entry(file_box, textvariable=self.var_source_lang, width=18).grid(
            row=2, column=1, sticky="w", padx=(310, 0), pady=pad
        )
        file_box.columnconfigure(1, weight=1)

        out_box = ttk.LabelFrame(parent, text=self._t("output", default="出力"))
        out_box.pack(fill="x", pady=(0, 10))
        self.rb_in = ttk.Radiobutton(
            out_box,
            text=self._t("inplace_overwrite", default="上書き（in-place）"),
            value="inplace",
            variable=self.var_out_mode,
            command=self._refresh_out_state,
        )
        self.rb_out = ttk.Radiobutton(
            out_box,
            text=self._t("file_output", default="別ファイルに出力"),
            value="out",
            variable=self.var_out_mode,
            command=self._refresh_out_state,
        )
        self.rb_in.grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.rb_out.grid(row=0, column=1, sticky="w", padx=pad, pady=pad)

        ttk.Label(out_box, text=self._t("out_file", default="out_file")).grid(
            row=1, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_out = ttk.Entry(out_box, textvariable=self.var_out_file)
        self.ent_out.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_out = ttk.Button(out_box, text=self._t("browse_button", default="参照"), command=self._browse_out)
        self.btn_out.grid(row=1, column=2, padx=pad, pady=pad)
        out_box.columnconfigure(1, weight=1)

        opt_box = ttk.LabelFrame(parent, text=self._t("options", default="オプション"))
        opt_box.pack(fill="x", pady=(0, 10))
        ttk.Label(opt_box, text=self._t("mismatch_policy", default="mismatch_policy")).grid(
            row=0, column=0, sticky="w", padx=pad, pady=pad
        )
        self.cmb_mp = ttk.Combobox(
            opt_box,
            textvariable=self.var_mismatch_policy,
            values=["min", "reuse_last"],
            state="readonly",
            width=12,
        )
        self.cmb_mp.grid(row=0, column=1, sticky="w", padx=pad, pady=pad)

        self.chk_cdata = ttk.Checkbutton(
            opt_box, text=self._t("update_cdata", default="update時にCDATAで包む"), variable=self.var_wrap_cdata
        )
        self.chk_cdata.grid(row=0, column=2, sticky="w", padx=pad, pady=pad)

        ttk.Label(opt_box, text=self._t("common_keys_save_dest_2", default="common keys保存先")).grid(
            row=1, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_keys = ttk.Entry(opt_box, textvariable=self.var_out_keys)
        self.ent_keys.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_keys = ttk.Button(opt_box, text=self._t("browse_button", default="参照"), command=self._browse_out_keys)
        self.btn_keys.grid(row=1, column=2, padx=pad, pady=pad)

        self.chk_report = ttk.Checkbutton(
            opt_box,
            text=self._t("fill", default="fillレポートを生成する"),
            variable=self.var_make_report,
            command=self._refresh_report_state,
        )
        self.chk_report.grid(row=2, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_report = ttk.Entry(opt_box, textvariable=self.var_report_file)
        self.ent_report.grid(row=2, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_report = ttk.Button(opt_box, text=self._t("browse_button", default="参照"), command=self._browse_report)
        self.btn_report.grid(row=2, column=2, padx=pad, pady=pad)
        opt_box.columnconfigure(1, weight=1)

        run_box = ttk.LabelFrame(parent, text=self._t("run_button", default="実行"))
        run_box.pack(fill="x", pady=(0, 10))
        self.btn_fill = ttk.Button(run_box, text=self._t("fill_2", default="fill"), command=self.run_fill)
        self.btn_common = ttk.Button(run_box, text=self._t("common", default="common"), command=self.run_common)
        self.btn_comment = ttk.Button(run_box, text=self._t("comment", default="comment"), command=self.run_comment)
        self.btn_update = ttk.Button(run_box, text=self._t("update_2", default="update"), command=self.run_update)
        self.btn_fill.grid(row=0, column=0, padx=pad, pady=pad, sticky="ew")
        self.btn_common.grid(row=0, column=1, padx=pad, pady=pad, sticky="ew")
        self.btn_comment.grid(row=0, column=2, padx=pad, pady=pad, sticky="ew")
        self.btn_update.grid(row=0, column=3, padx=pad, pady=pad, sticky="ew")
        for i in range(4):
            run_box.columnconfigure(i, weight=1)

    def _build_translate_editor_tab(self, parent: ttk.Frame, pad: int):
        setup_box = ttk.LabelFrame(parent, text=self._t("getting_started_translate_editor", default="ファイル読み込み"))
        setup_box.pack(fill="x", pady=(0, 10))

        ttk.Label(setup_box, text=self._t("translated_mod_dir", default="翻訳modフォルダ")).grid(
            row=0, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_translated_mod = ttk.Entry(
            setup_box, textvariable=self.var_translated_mod_dir
        )
        self.ent_translated_mod.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_translated_mod = ttk.Button(
            setup_box, text=self._t("browse_button", default="参照"), command=self._browse_translated_mod_dir
        )
        self.btn_translated_mod.grid(row=0, column=2, padx=pad, pady=pad)
        self.cmb_hist_translated_mod = ttk.Combobox(
            setup_box, values=[], state="readonly", width=28
        )
        self.cmb_hist_translated_mod.grid(row=0, column=3, sticky="ew", padx=pad, pady=pad)
        self._path_history.bind_combobox(
            key="translated_mod",
            combobox=self.cmb_hist_translated_mod,
            var=self.var_translated_mod_dir,
            on_selected=lambda v: self._set_path_with_history(
                "translated_mod", self.var_translated_mod_dir, v
            ),
        )

        ttk.Label(setup_box, text=self._t("source_mod_dir", default="元modフォルダ")).grid(
            row=1, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_source_mod = ttk.Entry(setup_box, textvariable=self.var_source_mod_dir)
        self.ent_source_mod.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_source_mod = ttk.Button(
            setup_box, text=self._t("browse_button", default="参照"), command=self._browse_source_mod_dir
        )
        self.btn_source_mod.grid(row=1, column=2, padx=pad, pady=pad)
        self.cmb_hist_source_mod = ttk.Combobox(
            setup_box, values=[], state="readonly", width=28
        )
        self.cmb_hist_source_mod.grid(row=1, column=3, sticky="ew", padx=pad, pady=pad)
        self._path_history.bind_combobox(
            key="source_mod",
            combobox=self.cmb_hist_source_mod,
            var=self.var_source_mod_dir,
            on_selected=lambda v: self._set_path_with_history(
                "source_mod", self.var_source_mod_dir, v
            ),
        )

        ttk.Label(setup_box, text=self._t("mod_cache", default="modキャッシュ")).grid(
            row=2, column=0, sticky="w", padx=pad, pady=pad
        )
        self.cmb_mod_cache = ttk.Combobox(
            setup_box,
            textvariable=self.var_mod_cache_selected,
            values=[],
            state="readonly",
            width=42,
        )
        self.cmb_mod_cache.grid(row=2, column=1, columnspan=2, sticky="ew", padx=pad, pady=pad)
        self.cmb_mod_cache.bind("<<ComboboxSelected>>", self._apply_selected_mod_cache)
        self.btn_mod_cache_apply = ttk.Button(
            setup_box, text=self._t("apply_cached", default="呼び出し"), command=self._apply_selected_mod_cache
        )
        self.btn_mod_cache_apply.grid(row=2, column=3, padx=pad, pady=pad, sticky="ew")
        self._refresh_mod_pair_cache_widget()

        self.btn_te_load_folders = ttk.Button(
            setup_box, text=self._t("dir_load", default="フォルダ読み込み"), command=self._load_translate_editor_folders
        )
        self.btn_te_load_folders.grid(row=3, column=0, padx=pad, pady=pad, sticky="ew")
        mode_box = ttk.Frame(setup_box)
        mode_box.grid(row=3, column=3, padx=pad, pady=pad, sticky="e")
        self.rb_te_mode_all = ttk.Radiobutton(
            mode_box,
            text=self._t("xml_2", default="全XML"),
            value="all",
            variable=self.var_te_xml_mode,
            command=self._on_te_xml_mode_changed,
        )
        self.rb_te_mode_all.pack(side="left")
        self.rb_te_mode_individual = ttk.Radiobutton(
            mode_box,
            text=self._t("individual", default="個別"),
            value="individual",
            variable=self.var_te_xml_mode,
            command=self._on_te_xml_mode_changed,
        )
        self.rb_te_mode_individual.pack(side="left", padx=(8, 0))
        ttk.Label(setup_box, textvariable=self.var_te_folder_status).grid(
            row=3, column=1, columnspan=2, sticky="w", padx=pad, pady=pad
        )

        ttk.Label(setup_box, text=self._t("target_mode", default="対象モード")).grid(
            row=4, column=0, sticky="w", padx=pad, pady=pad
        )
        ttk.Label(
            setup_box,
            text=self._t("xml_individual_xml", default="ラジオで全XMLまたは個別XMLを切替"),
        ).grid(row=4, column=1, columnspan=3, sticky="w", padx=pad, pady=pad)

        ttk.Label(setup_box, text=self._t("target_xml_individual", default="target XML（個別）")).grid(
            row=5, column=0, sticky="w", padx=pad, pady=pad
        )
        self.cmb_te_target_xml = ttk.Combobox(
            setup_box,
            textvariable=self.var_te_target_xml_name,
            values=[],
            state="readonly",
            width=42,
        )
        self.cmb_te_target_xml.grid(row=5, column=1, columnspan=3, sticky="ew", padx=pad, pady=pad)
        self.cmb_te_target_xml.bind("<<ComboboxSelected>>", self._on_te_individual_xml_selected)

        ttk.Label(setup_box, text=self._t("source_xml_individual", default="source XML（個別）")).grid(
            row=6, column=0, sticky="w", padx=pad, pady=pad
        )
        self.cmb_te_source_xml = ttk.Combobox(
            setup_box,
            textvariable=self.var_te_source_xml_name,
            values=[],
            state="readonly",
            width=42,
        )
        self.cmb_te_source_xml.grid(row=6, column=1, columnspan=3, sticky="ew", padx=pad, pady=pad)
        self.cmb_te_source_xml.bind("<<ComboboxSelected>>", self._on_te_individual_xml_selected)

        ttk.Label(setup_box, text=self._t("target_lang", default="target_lang")).grid(
            row=7, column=0, sticky="w", padx=pad, pady=pad
        )
        self.cmb_te_target_lang = ttk.Combobox(
            setup_box,
            textvariable=self.var_target_lang,
            values=[],
            state="readonly",
            width=18,
        )
        self.cmb_te_target_lang.grid(row=7, column=1, sticky="w", padx=pad, pady=pad)
        ttk.Label(setup_box, text=self._t("source_lang", default="source_lang")).grid(
            row=7, column=1, sticky="w", padx=(220, 0), pady=pad
        )
        self.cmb_te_source_lang = ttk.Combobox(
            setup_box,
            textvariable=self.var_source_lang,
            values=[],
            state="readonly",
            width=18,
        )
        self.cmb_te_source_lang.grid(row=7, column=1, sticky="w", padx=(310, 0), pady=pad)
        self.btn_editor_load = ttk.Button(
            setup_box,
            text=self._t("target_load", default="ターゲット読込"),
            command=self.run_editor_load_targets,
        )
        self.btn_editor_load.grid(row=7, column=3, padx=pad, pady=pad, sticky="e")

        # Workspace loading has moved to File -> 読み込み; keep legacy widgets hidden for compatibility.
        for hidden_row in (0, 1, 2):
            for w in setup_box.grid_slaves(row=hidden_row):
                w.grid_remove()
        self.btn_te_load_folders.grid_remove()

        self._refresh_te_xml_mode_widgets()
        setup_box.columnconfigure(1, weight=1)
        setup_box.columnconfigure(3, weight=1)

        editor_box = ttk.LabelFrame(parent, text=self._t("target_edit_target_lang", default="エディット"))
        editor_box.pack(fill="both", expand=True, pady=(0, 10))

        editor_ctl = ttk.Frame(editor_box)
        editor_ctl.pack(fill="x", padx=pad, pady=(pad, 0))
        self.ent_editor_filter = AutocompleteEntry(
            editor_ctl,
            build_editor_filter_suggestions,
            textvariable=self.var_editor_filter,
        )
        self.ent_editor_filter.pack(side="left", fill="x", expand=True, padx=(6, 6))
        self.var_editor_filter.trace_add("write", lambda *_: self._schedule_editor_preview_refresh())
        ttk.Label(
            editor_ctl,
            text=self._t("filter_status_same_status_same", default="filter (status:same / -status:same)"),
        ).pack(side="left", padx=(0, 6))
        self.btn_editor_insert_missing = ttk.Button(
            editor_ctl,
            text=self._t("insert_missing_keys", default="不足キー挿入"),
            command=self.run_editor_insert_missing_target,
        )
        self.btn_editor_insert_missing.pack(side="left", padx=(12, 0))

        ttk.Label(editor_box, textvariable=self.var_editor_status).pack(anchor="w", padx=pad, pady=(6, 0))
        ttk.Label(editor_box, textvariable=self.var_editor_detail).pack(anchor="w", padx=pad, pady=(2, 0))
        ttk.Label(editor_box, textvariable=self.var_editor_progress, foreground="#555").pack(anchor="w", padx=pad, pady=(0, 2))

        editor_panes = tk.PanedWindow(
            editor_box,
            orient="vertical",
            sashrelief="raised",
            bd=0,
        )
        editor_panes.pack(fill="both", expand=True, padx=pad, pady=pad)

        editor_list_pane = ttk.Frame(editor_panes)
        editor_list_wrap = ttk.Frame(editor_list_pane)
        editor_list_wrap.pack(fill="both", expand=True)
        self.tv_editor = ttk.Treeview(
            editor_list_wrap,
            columns=("file", "id", "src", "tgt", "status", "dirty"),
            show="headings",
            height=8,
        )
        self.tv_editor.heading("file", text=self._t("file", default="file"))
        self.tv_editor.heading("id", text=self._t("id_id_x", default="id#idx"))
        self.tv_editor.heading("src", text=self._t("source_2", default="source"))
        self.tv_editor.heading("tgt", text=self._t("target", default="target"))
        self.tv_editor.heading("status", text=self._t("status", default="status"))
        self.tv_editor.heading("dirty", text=self._t("ui_msg_265", default="*"))
        self.tv_editor.column("file", width=180, stretch=False)
        self.tv_editor.column("id", width=200, stretch=False)
        self.tv_editor.column("src", width=260, stretch=True)
        self.tv_editor.column("tgt", width=260, stretch=True)
        self.tv_editor.column("status", width=100, stretch=False)
        self.tv_editor.column("dirty", width=40, stretch=False)
        sb_editor_list_y = ttk.Scrollbar(editor_list_wrap, orient="vertical", command=self.tv_editor.yview)
        sb_editor_list_x = ttk.Scrollbar(editor_list_wrap, orient="horizontal", command=self.tv_editor.xview)
        self.tv_editor.configure(
            yscrollcommand=sb_editor_list_y.set,
            xscrollcommand=sb_editor_list_x.set,
        )
        self.tv_editor.grid(row=0, column=0, sticky="nsew")
        sb_editor_list_y.grid(row=0, column=1, sticky="ns")
        sb_editor_list_x.grid(row=1, column=0, sticky="ew")
        editor_list_wrap.columnconfigure(0, weight=1)
        editor_list_wrap.rowconfigure(0, weight=1)
        self.tv_editor.bind("<Double-1>", self._on_editor_double_click)
        self.tv_editor.bind("<<TreeviewSelect>>", self._on_editor_row_selected)
        self.tv_editor.bind("<Control-z>", self._on_editor_ctrl_z)
        self.tv_editor.bind("<Control-y>", self._on_editor_ctrl_y)
        self.tv_editor.bind("<Control-c>", self._on_editor_ctrl_c)
        self.tv_editor.bind("<Control-C>", self._on_editor_ctrl_c)
        self.tv_editor.bind("<Control-s>", self._on_editor_ctrl_s)
        self.tv_editor.bind("<Control-S>", self._on_editor_ctrl_shift_s)
        self.tv_editor.bind("<Control-f>", self._on_editor_ctrl_f)
        self.tv_editor.bind("<Control-l>", self._on_editor_ctrl_l)
        self.tv_editor.bind("<Control-L>", self._on_editor_ctrl_l)
        self.tv_editor.bind("<Control-h>", self._on_editor_ctrl_h)
        self.tv_editor.bind("<Control-H>", self._on_editor_ctrl_h)
        self.tv_editor.bind("<Button-3>", self._on_editor_right_click)
        self.tv_editor.bind("<F3>", lambda e: self._editor_jump_untranslated(forward=True))
        self.tv_editor.bind("<Shift-F3>", lambda e: self._editor_jump_untranslated(forward=False))
        self.tv_editor.bind("<Control-Shift-KeyPress-C>", lambda e: self._editor_copy_selected_rows_tsv())
        self.tv_editor.bind("<Control-Shift-KeyPress-V>", lambda e: self._editor_import_tsv_from_clipboard())
        self.tv_editor.tag_configure("status_untranslated", background="#FFF3CD")
        self.tv_editor.tag_configure("status_blank_target", background="#FFD6A5")
        self.tv_editor.tag_configure("status_skipped", background="#E0E0E0")
        self.tv_editor.tag_configure("status_missing_target", background="#FFDEDE")
        self.tv_editor.tag_configure("status_missing_source", background="#E8D5FF")
        self.tv_editor.tag_configure("status_different", background="#D5EAFF")
        editor_panes.add(editor_list_pane, minsize=140)

        self.editor_list_menu = tk.Menu(self, tearoff=0)
        self.editor_list_menu.add_command(label=self._t("copy", default="セルをコピー"), command=self._copy_editor_current_cell)
        self.editor_list_menu.add_separator()
        self.editor_list_menu.add_command(label=self._t("file_copy", default="fileをコピー"), command=lambda: self._copy_editor_field("file"))
        self.editor_list_menu.add_command(label=self._t("id_copy", default="IDをコピー"), command=lambda: self._copy_editor_field("id"))
        self.editor_list_menu.add_command(
            label=self._t("source_copy", default="sourceをコピー"), command=lambda: self._copy_editor_field("source")
        )
        self.editor_list_menu.add_command(
            label=self._t("target_copy", default="targetをコピー"), command=lambda: self._copy_editor_field("target")
        )
        self.editor_list_menu.add_command(
            label=self._t("status_copy", default="statusをコピー"), command=lambda: self._copy_editor_field("status")
        )
        self.editor_list_menu.add_command(label=self._t("dirty_copy", default="dirtyをコピー"), command=lambda: self._copy_editor_field("dirty"))
        self.editor_list_menu.add_separator()
        self.editor_list_menu.add_command(label=self._t("row_tsv_copy", default="行をTSVコピー (全列)"), command=lambda: self._copy_editor_field("row"))
        self.editor_list_menu.add_command(label=self._t("selected_row_tsv_copy_id_target", default="選択行をTSVコピー (id+target)"), command=self._editor_copy_selected_rows_tsv)
        self.editor_list_menu.add_command(label=self._t("tsv_id_target", default="TSVからインポート (id+target)"), command=self._editor_import_tsv_from_clipboard)
        self.editor_list_menu.add_separator()
        self.editor_list_menu.add_command(
            label=self._t("this_row_translation", default="この行を機械翻訳..."),
            command=self._run_mt_popup_for_current_row,
        )
        self.editor_list_menu.add_command(
            label=self._t("this_row_google_translation_web_open", default="この行をGoogle翻訳(Web)で開く"),
            command=self._open_google_translate_for_current_row,
        )
        self.editor_list_menu.add_command(
            label=self._t("target_translation", default="全対象を機械翻訳"),
            command=self._run_mt_from_editor_context,
        )
        self.editor_list_menu.add_separator()
        self.editor_list_menu.add_command(
            label=self._t("mod_rules_source_target_add", default="このmodの変換ルールにsource/targetを追加"),
            command=self._add_editor_row_term_to_mod_rules,
        )
        self.editor_list_menu.add_command(
            label=self._t("generic_rules_source_target_add", default="汎用置換ルールにsource/targetを追加"),
            command=self._add_editor_row_term_to_generic_rules,
        )
        self.editor_list_menu.add_separator()
        self.editor_list_menu.add_command(
            label=self._t("missing_keys_xml_this_row", default="不足キーをXMLに挿入（この行）"),
            command=self.run_editor_insert_selected_missing_target,
        )

        editor_source_pane = ttk.Frame(editor_panes)
        ttk.Label(editor_source_pane, textvariable=self.var_editor_source_header).pack(
            anchor="w", pady=(0, 2)
        )
        editor_source_wrap = ttk.Frame(editor_source_pane)
        editor_source_wrap.pack(fill="both", expand=True)
        self.txt_editor_source = tk.Text(
            editor_source_wrap,
            wrap="none",
            height=4,
            font=("Consolas", 10),
        )
        sb_editor_source_y = ttk.Scrollbar(
            editor_source_wrap, orient="vertical", command=self.txt_editor_source.yview
        )
        sb_editor_source_x = ttk.Scrollbar(
            editor_source_wrap, orient="horizontal", command=self.txt_editor_source.xview
        )
        self.txt_editor_source.configure(
            yscrollcommand=sb_editor_source_y.set,
            xscrollcommand=sb_editor_source_x.set,
        )
        self.txt_editor_source.grid(row=0, column=0, sticky="nsew")
        sb_editor_source_y.grid(row=0, column=1, sticky="ns")
        sb_editor_source_x.grid(row=1, column=0, sticky="ew")
        editor_source_wrap.columnconfigure(0, weight=1)
        editor_source_wrap.rowconfigure(0, weight=1)
        self.txt_editor_source.configure(state="disabled")
        self.txt_editor_source.bind("<Control-f>", self._on_editor_ctrl_f)
        self.txt_editor_source.bind("<Control-F>", self._on_editor_ctrl_f)
        self.txt_editor_source.bind("<Control-h>", self._on_editor_ctrl_h)
        self.txt_editor_source.bind("<Control-H>", self._on_editor_ctrl_h)
        self.txt_editor_source.bind("<Button-3>", self._on_editor_source_right_click)
        editor_panes.add(editor_source_pane, minsize=90)

        editor_text_pane = ttk.Frame(editor_panes)
        editor_text_wrap = ttk.Frame(editor_text_pane)
        editor_text_wrap.pack(fill="both", expand=True)
        self.txt_editor_body = tk.Text(
            editor_text_wrap,
            wrap="none",
            undo=True,
            height=10,
            font=("Consolas", 10),
        )
        sb_editor_y = ttk.Scrollbar(editor_text_wrap, orient="vertical", command=self.txt_editor_body.yview)
        sb_editor_x = ttk.Scrollbar(editor_text_wrap, orient="horizontal", command=self.txt_editor_body.xview)
        self.txt_editor_body.configure(yscrollcommand=sb_editor_y.set, xscrollcommand=sb_editor_x.set)
        self.txt_editor_body.grid(row=0, column=0, sticky="nsew")
        sb_editor_y.grid(row=0, column=1, sticky="ns")
        sb_editor_x.grid(row=1, column=0, sticky="ew")
        editor_text_wrap.columnconfigure(0, weight=1)
        editor_text_wrap.rowconfigure(0, weight=1)

        self.txt_editor_body.bind("<Control-z>", self._on_editor_ctrl_z)
        self.txt_editor_body.bind("<Control-y>", self._on_editor_ctrl_y)
        self.txt_editor_body.bind("<<Modified>>", self._on_editor_text_modified)
        self.txt_editor_body.bind("<Control-s>", self._on_editor_ctrl_s)
        self.txt_editor_body.bind("<Control-S>", self._on_editor_ctrl_shift_s)
        self.txt_editor_body.bind("<Control-f>", self._on_editor_ctrl_f)
        self.txt_editor_body.bind("<Control-l>", self._on_editor_ctrl_l)
        self.txt_editor_body.bind("<Control-L>", self._on_editor_ctrl_l)
        self.txt_editor_body.bind("<Control-h>", self._on_editor_ctrl_h)
        self.txt_editor_body.bind("<Control-H>", self._on_editor_ctrl_h)
        self.txt_editor_body.bind("<Control-space>", self._open_snippet_popup)
        self.txt_editor_body.bind("<Button-3>", self._on_editor_text_right_click)
        editor_panes.add(editor_text_pane, minsize=140)

        self.editor_source_menu = tk.Menu(self, tearoff=0)
        self.editor_source_menu.add_command(
            label=self._t("this_row_translation", default="この行を機械翻訳..."),
            command=self._run_mt_popup_for_current_row,
        )
        self.editor_source_menu.add_command(
            label=self._t("this_row_google_translation_web_open", default="この行をGoogle翻訳(Web)で開く"),
            command=self._open_google_translate_for_current_row,
        )
        self.editor_source_menu.add_separator()
        self.editor_source_menu.add_command(
            label=self._t("target_translation", default="全対象を機械翻訳"),
            command=self._run_mt_from_editor_context,
        )
        self.editor_source_menu.add_separator()
        self.editor_source_menu.add_command(
            label=self._t("copy_2", default="コピー"),
            command=lambda: self.txt_editor_source.event_generate("<<Copy>>"),
        )
        self.editor_source_menu.add_separator()
        self.editor_source_menu.add_command(
            label=self._t("filter_search", default="この語でフィルタ検索"),
            command=lambda: self._editor_search_with_selection(self.txt_editor_source),
        )
        self.editor_source_menu.add_command(
            label=self._t("translated_text_bulk_replace", default="検索..."),
            command=lambda: self._editor_bulk_replace_in_targets(self.txt_editor_source),
        )
        self.editor_source_menu.add_separator()
        self.editor_source_menu.add_command(
            label=self._t("mod_rules_source_target_add", default="このmodの変換ルールにsource/targetを追加"),
            command=self._add_editor_row_term_to_mod_rules,
        )
        self.editor_source_menu.add_command(
            label=self._t("generic_rules_source_target_add", default="汎用置換ルールにsource/targetを追加"),
            command=self._add_editor_row_term_to_generic_rules,
        )
        self.editor_source_menu.add_separator()
        self.editor_source_menu.add_command(
            label=self._t("translation_s_id", default="翻訳不要にマーク (このSIDのみ)"),
            command=lambda: self._mark_skip_translation("sid"),
        )
        self.editor_source_menu.add_command(
            label=self._t("translation_source", default="翻訳不要にマーク (同じ原語も含む)"),
            command=lambda: self._mark_skip_translation("text"),
        )
        self.editor_source_menu.add_command(
            label=self._t("translation", default="翻訳不要マークを解除"),
            command=self._unmark_skip_translation,
        )
        self.editor_text_menu = tk.Menu(self, tearoff=0)
        self.editor_text_menu.add_command(
            label=self._t("this_row_translation", default="この行を機械翻訳..."),
            command=self._run_mt_popup_for_current_row,
        )
        self.editor_text_menu.add_command(
            label=self._t("this_row_google_translation_web_open", default="この行をGoogle翻訳(Web)で開く"),
            command=self._open_google_translate_for_current_row,
        )
        self.editor_text_menu.add_separator()
        self.editor_text_menu.add_command(
            label=self._t("target_translation", default="全対象を機械翻訳"),
            command=self._run_mt_from_editor_context,
        )
        self.editor_text_menu.add_separator()
        self.editor_text_menu.add_command(
            label=self._t("cut", default="切り取り"),
            command=lambda: self.txt_editor_body.event_generate("<<Cut>>"),
        )
        self.editor_text_menu.add_command(
            label=self._t("copy_2", default="コピー"),
            command=lambda: self.txt_editor_body.event_generate("<<Copy>>"),
        )
        self.editor_text_menu.add_command(
            label=self._t("ui_msg_326", default="貼り付け"),
            command=lambda: self.txt_editor_body.event_generate("<<Paste>>"),
        )
        self.editor_text_menu.add_separator()
        self.editor_text_menu.add_command(
            label=self._t("filter_search", default="この語でフィルタ検索"),
            command=lambda: self._editor_search_with_selection(self.txt_editor_body),
        )
        self.editor_text_menu.add_command(
            label=self._t("translated_text_bulk_replace", default="検索..."),
            command=lambda: self._editor_bulk_replace_in_targets(self.txt_editor_body),
        )
        self.editor_text_menu.add_separator()
        self.editor_text_menu.add_command(
            label=self._t("mod_rules_source_target_add", default="このmodの変換ルールにsource/targetを追加"),
            command=self._add_editor_row_term_to_mod_rules,
        )
        self.editor_text_menu.add_command(
            label=self._t("generic_rules_source_target_add", default="汎用置換ルールにsource/targetを追加"),
            command=self._add_editor_row_term_to_generic_rules,
        )
        self.editor_text_menu.add_separator()
        self.editor_text_menu.add_command(
            label=self._t("ctrl_space", default="スニペット挿入... (Ctrl+Space)"),
            command=self._open_snippet_popup,
        )
        self.editor_text_menu.add_command(
            label=self._t("ui_msg_328", default="スニペット管理..."),
            command=self._open_snippet_manager,
        )

        # Internal area names for future instructions/debugging. These are not shown in the UI.
        self.translate_editor_part_names = {
            "te_load_setup": setup_box,
            "te_editor_area": editor_box,
            "te_filter_bar": editor_ctl,
            "te_row_list": self.tv_editor,
            "te_source_pane": self.txt_editor_source,
            "te_target_pane": self.txt_editor_body,
        }

    def _build_memory_tab(self, parent: ttk.Frame, pad: int):
        box = ttk.LabelFrame(parent, text=self._t("source_mod_translated_mod_tsv_tmx", default="原語mod + 翻訳mod から TSV/TMX 生成"))
        box.pack(fill="x", pady=(0, 10))

        ttk.Label(box, text=self._t("translated_mod_dir", default="翻訳modフォルダ")).grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mem_translated_mod = ttk.Entry(
            box, textvariable=self.var_mem_translated_mod_dir
        )
        self.ent_mem_translated_mod.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_mem_translated_mod = ttk.Button(
            box, text=self._t("browse_button", default="参照"), command=self._browse_mem_translated_mod_dir
        )
        self.btn_mem_translated_mod.grid(row=0, column=2, padx=pad, pady=pad)
        self.cmb_hist_mem_translated_mod = ttk.Combobox(
            box, values=[], state="readonly", width=28
        )
        self.cmb_hist_mem_translated_mod.grid(row=0, column=3, sticky="ew", padx=pad, pady=pad)
        self._path_history.bind_combobox(
            key="memory_translated_mod",
            combobox=self.cmb_hist_mem_translated_mod,
            var=self.var_mem_translated_mod_dir,
            on_selected=lambda v: self._set_path_with_history(
                "memory_translated_mod", self.var_mem_translated_mod_dir, v
            ),
        )

        ttk.Label(box, text=self._t("source_mod_dir_2", default="原語modフォルダ")).grid(row=1, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mem_source_mod = ttk.Entry(box, textvariable=self.var_mem_source_mod_dir)
        self.ent_mem_source_mod.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_mem_source_mod = ttk.Button(
            box, text=self._t("browse_button", default="参照"), command=self._browse_mem_source_mod_dir
        )
        self.btn_mem_source_mod.grid(row=1, column=2, padx=pad, pady=pad)
        self.cmb_hist_mem_source_mod = ttk.Combobox(box, values=[], state="readonly", width=28)
        self.cmb_hist_mem_source_mod.grid(row=1, column=3, sticky="ew", padx=pad, pady=pad)
        self._path_history.bind_combobox(
            key="memory_source_mod",
            combobox=self.cmb_hist_mem_source_mod,
            var=self.var_mem_source_mod_dir,
            on_selected=lambda v: self._set_path_with_history(
                "memory_source_mod", self.var_mem_source_mod_dir, v
            ),
        )

        self.btn_mem_load = ttk.Button(box, text=self._t("dir_load", default="フォルダ読み込み"), command=self._load_memory_mod_folder)
        self.btn_mem_load.grid(row=2, column=0, padx=pad, pady=pad, sticky="ew")
        ttk.Label(box, textvariable=self.var_mem_status).grid(
            row=2, column=1, columnspan=3, sticky="w", padx=pad, pady=pad
        )

        ttk.Label(box, text=self._t("xml_search", default="XML検索")).grid(row=3, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mem_xml_search = ttk.Entry(box, textvariable=self.var_mem_xml_search)
        self.ent_mem_xml_search.grid(row=3, column=1, columnspan=3, sticky="ew", padx=pad, pady=pad)
        self.var_mem_xml_search.trace_add("write", lambda *_: self._apply_mem_xml_search())

        ttk.Label(box, text=self._t("target_xml", default="対象XML")).grid(row=4, column=0, sticky="w", padx=pad, pady=pad)
        self.cmb_mem_xml = ttk.Combobox(
            box,
            textvariable=self.var_mem_xml_name,
            values=[],
            state="readonly",
            width=48,
        )
        self.cmb_mem_xml.grid(row=4, column=1, columnspan=3, sticky="ew", padx=pad, pady=pad)
        box.columnconfigure(1, weight=1)
        box.columnconfigure(3, weight=1)

        fmt_box = ttk.LabelFrame(parent, text=self._t("output_settings", default="出力設定"))
        fmt_box.pack(fill="x", pady=(0, 10))

        ttk.Radiobutton(
            fmt_box,
            text=self._t("tsv_3", default="TSV"),
            value="tsv",
            variable=self.var_mem_format,
            command=self._sync_memory_output_ext,
        ).grid(row=0, column=0, padx=pad, pady=pad, sticky="w")
        ttk.Radiobutton(
            fmt_box,
            text=self._t("tmx", default="TMX"),
            value="tmx",
            variable=self.var_mem_format,
            command=self._sync_memory_output_ext,
        ).grid(row=0, column=1, padx=pad, pady=pad, sticky="w")

        ttk.Radiobutton(
            fmt_box,
            text=self._t("select_xml", default="選択XMLのみ"),
            value="selected",
            variable=self.var_mem_scope,
        ).grid(row=0, column=2, padx=pad, pady=pad, sticky="w")
        ttk.Radiobutton(
            fmt_box,
            text=self._t("xml_2", default="全XML"),
            value="all",
            variable=self.var_mem_scope,
        ).grid(row=0, column=3, padx=pad, pady=pad, sticky="w")

        ttk.Label(fmt_box, text=self._t("tmx_source_lang", default="TMX source_lang")).grid(row=1, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mem_source_lang = ttk.Entry(fmt_box, textvariable=self.var_mem_source_lang, width=10)
        self.ent_mem_source_lang.grid(row=1, column=1, sticky="w", padx=pad, pady=pad)

        ttk.Label(fmt_box, text=self._t("output_file", default="出力ファイル")).grid(row=2, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mem_out = ttk.Entry(fmt_box, textvariable=self.var_mem_out_file)
        self.ent_mem_out.grid(row=2, column=1, columnspan=2, sticky="ew", padx=pad, pady=pad)
        self.btn_mem_out = ttk.Button(fmt_box, text=self._t("browse_button", default="参照"), command=self._browse_mem_out_file)
        self.btn_mem_out.grid(row=2, column=3, padx=pad, pady=pad, sticky="ew")
        fmt_box.columnconfigure(2, weight=1)

        self.btn_mem_export = ttk.Button(parent, text=self._t("tsv_tmx_2", default="TSV/TMX生成"), command=self.run_export_memory)
        self.btn_mem_export.pack(fill="x", padx=pad, pady=(0, 10))

    def _build_options_tab(self, parent: ttk.Frame, pad: int):
        storage_box = ttk.LabelFrame(parent, text=self._t("save_dest", default="保存先"))
        storage_box.pack(fill="x", pady=(0, 10))
        ttk.Label(storage_box, text=self._t("settings_cache_save_dest", default="設定/キャッシュ保存先")).grid(
            row=0, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_storage_root = ttk.Entry(storage_box, textvariable=self.var_storage_root)
        self.ent_storage_root.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_storage_root = ttk.Button(
            storage_box,
            text=self._t("browse_button", default="参照"),
            command=self._browse_storage_root_dir,
        )
        self.btn_storage_root.grid(row=0, column=2, padx=pad, pady=pad)
        self.btn_storage_root_save = ttk.Button(
            storage_box,
            text=self._t("save_dest_save", default="保存先を保存"),
            command=self._save_storage_root_options,
        )
        self.btn_storage_root_save.grid(row=0, column=3, padx=pad, pady=pad, sticky="ew")
        ttk.Label(
            storage_box,
            text=self._t("dir_settings_cache_create_save", default="指定フォルダ配下に settings / cache を作成して保存します"),
        ).grid(row=1, column=0, columnspan=4, sticky="w", padx=pad, pady=(0, pad))
        storage_box.columnconfigure(1, weight=1)
        storage_box.columnconfigure(3, weight=1)

        common_box = ttk.LabelFrame(parent, text=self._t("path", default="共通パス"))
        common_box.pack(fill="x", pady=(0, 10))
        ttk.Label(common_box, text=self._t("dd_dir_2", default="DDフォルダ")).grid(
            row=0, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_dd_root = ttk.Entry(common_box, textvariable=self.var_dd_root)
        self.ent_dd_root.grid(row=0, column=1, sticky="ew", padx=pad, pady=pad)
        self.btn_dd_root = ttk.Button(common_box, text=self._t("browse_button", default="参照"), command=self._browse_dd_root)
        self.btn_dd_root.grid(row=0, column=2, padx=pad, pady=pad)
        self.cmb_hist_dd_root = ttk.Combobox(common_box, values=[], state="readonly", width=28)
        self.cmb_hist_dd_root.grid(row=0, column=3, sticky="ew", padx=pad, pady=pad)
        self._path_history.bind_combobox(
            key="dd_root",
            combobox=self.cmb_hist_dd_root,
            var=self.var_dd_root,
            on_selected=lambda v: self._set_path_with_history("dd_root", self.var_dd_root, v),
        )
        common_box.columnconfigure(1, weight=1)
        common_box.columnconfigure(3, weight=1)

        ui_lang_box = ttk.LabelFrame(parent, text=self._t("ui_language", default="UI言語"))
        ui_lang_box.pack(fill="x", pady=(0, 10))
        ttk.Label(ui_lang_box, text=self._t("display_language", default="表示言語")).grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.cmb_ui_lang = ttk.Combobox(
            ui_lang_box,
            textvariable=self.var_ui_lang,
            values=["ja", "en"],
            state="readonly",
            width=10,
        )
        self.cmb_ui_lang.grid(row=0, column=1, sticky="w", padx=pad, pady=pad)
        self.btn_ui_lang_save = ttk.Button(
            ui_lang_box,
            text=self._t("save_ui_language", default="UI言語を保存"),
            command=self._save_ui_language_options,
        )
        self.btn_ui_lang_save.grid(row=0, column=2, sticky="e", padx=pad, pady=pad)
        ttk.Label(
            ui_lang_box,
            text=self._t("restart_required_to_apply_changes", default="反映には再起動が必要です"),
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        ui_lang_box.columnconfigure(2, weight=1)

        mt_box = ttk.LabelFrame(parent, text=self._t("translation_options", default="機械翻訳オプション"))
        mt_box.pack(fill="x", pady=(0, 10))

        ttk.Label(mt_box, text=self._t("prov_id_er", default="provider")).grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.cmb_mt_provider = ttk.Combobox(
            mt_box,
            textvariable=self.var_mt_provider,
            values=["mock", "openai", "deepl", "gas"],
            state="readonly",
            width=10,
        )
        self.cmb_mt_provider.grid(row=0, column=1, sticky="w", padx=pad, pady=pad)
        self.cmb_mt_provider.bind("<<ComboboxSelected>>", self._on_mt_provider_selected)

        ttk.Label(mt_box, text=self._t("api_key_token_env", default="api_key / token (.env)")).grid(
            row=0, column=2, sticky="w", padx=pad, pady=pad
        )
        self.ent_mt_api_key = ttk.Entry(mt_box, textvariable=self.var_mt_api_key, show="*")
        self.ent_mt_api_key.grid(row=0, column=3, sticky="ew", padx=pad, pady=pad)

        ttk.Label(mt_box, text=self._t("model", default="model")).grid(row=1, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mt_model = ttk.Entry(mt_box, textvariable=self.var_mt_model)
        self.ent_mt_model.grid(row=1, column=1, sticky="ew", padx=pad, pady=pad)

        ttk.Label(mt_box, text=self._t("base_url_gas_url", default="base_url / GAS URL")).grid(row=1, column=2, sticky="w", padx=pad, pady=pad)
        self.ent_mt_base_url = ttk.Entry(mt_box, textvariable=self.var_mt_base_url)
        self.ent_mt_base_url.grid(row=1, column=3, sticky="ew", padx=pad, pady=pad)

        ttk.Label(mt_box, text=self._t("limit", default="limit")).grid(row=2, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_mt_limit = ttk.Entry(mt_box, textvariable=self.var_mt_limit, width=10)
        self.ent_mt_limit.grid(row=2, column=1, sticky="w", padx=pad, pady=pad)

        self.chk_mt_overwrite = ttk.Checkbutton(
            mt_box, text=self._t("ui_msg_290", default="既存訳を上書き"), variable=self.var_mt_overwrite_non_empty
        )
        self.chk_mt_overwrite.grid(row=2, column=2, sticky="w", padx=pad, pady=pad)
        self.var_mt_overwrite_non_empty.set(True)
        self.chk_mt_overwrite.state(["selected", "disabled"])

        self.btn_mt_save = ttk.Button(mt_box, text=self._t("api_url_save", default="API/URL保存"), command=self._save_mt_options)
        self.btn_mt_save.grid(row=2, column=3, sticky="e", padx=pad, pady=pad)
        self.btn_mt_test = ttk.Button(
            mt_box,
            text=self._t("mt_provider_test_button", default="MT疎通テスト"),
            command=self.run_mt_provider_test,
        )
        self.btn_mt_test.grid(row=3, column=3, sticky="e", padx=pad, pady=(0, pad))

        ttk.Label(
            mt_box,
            text=self._t("translation_run_translate_editor_translated_text_apply_cached", default="翻訳実行は translateEditor の訳文欄を右クリックして呼び出し"),
        ).grid(row=4, column=0, columnspan=4, sticky="w", padx=pad, pady=(0, pad))

        mt_box.columnconfigure(1, weight=1)
        mt_box.columnconfigure(3, weight=1)

        search_box = ttk.LabelFrame(parent, text=self._t("search_options", default="検索オプション"))
        search_box.pack(fill="x", pady=(0, 10))
        ttk.Label(search_box, text=self._t("editor_fuzzy_0_100", default="editor fuzzy閾値 (0-100)")).grid(
            row=0, column=0, sticky="w", padx=pad, pady=pad
        )
        self.ent_editor_fuzzy_threshold = ttk.Entry(
            search_box,
            textvariable=self.var_editor_fuzzy_threshold,
            width=10,
        )
        self.ent_editor_fuzzy_threshold.grid(row=0, column=1, sticky="w", padx=pad, pady=pad)
        self.btn_search_opt_save = ttk.Button(
            search_box,
            text=self._t("search_settings_save", default="検索設定保存"),
            command=self._save_search_options,
        )
        self.btn_search_opt_save.grid(row=0, column=2, sticky="e", padx=pad, pady=pad)
        ttk.Label(
            search_box,
            text=self._t("65_80", default="値が高いほど厳密一致寄り（推奨: 65-80）"),
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        search_box.columnconfigure(2, weight=1)

        autocp_box = ttk.LabelFrame(parent, text=self._t("autocp_options", default="AutoCpオプション"))
        autocp_box.pack(fill="x", pady=(0, 10))
        ttk.Label(autocp_box, text=self._t("timeout_sec", default="timeout(秒)")).grid(row=0, column=0, sticky="w", padx=pad, pady=pad)
        self.ent_autocp_timeout_sec = ttk.Entry(
            autocp_box,
            textvariable=self.var_autocp_timeout_sec,
            width=10,
        )
        self.ent_autocp_timeout_sec.grid(row=0, column=1, sticky="w", padx=pad, pady=pad)
        self.btn_autocp_opt_save = ttk.Button(
            autocp_box,
            text=self._t("autocp_settings_save", default="AutoCp設定保存"),
            command=self._save_autocp_options,
        )
        self.btn_autocp_opt_save.grid(row=0, column=2, sticky="e", padx=pad, pady=pad)
        self.chk_autocp_keep_colours = ttk.Checkbutton(
            autocp_box,
            text=self._t("workshop_resources_colours_source_mod", default="workshop時、resources/colours を原語modに残す"),
            variable=self.var_autocp_keep_injected_colours,
        )
        self.chk_autocp_keep_colours.grid(row=1, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        ttk.Label(
            autocp_box,
            text=self._t("loc2_create_localization_exe", default="loc2作成時に localization.exe を待機する上限時間"),
        ).grid(row=2, column=0, columnspan=3, sticky="w", padx=pad, pady=(0, pad))
        autocp_box.columnconfigure(2, weight=1)

    def _build_scrollable_tab(self, parent: ttk.Frame) -> ttk.Frame:
        shell = ttk.Frame(parent)
        shell.pack(fill="both", expand=True)

        canvas = tk.Canvas(shell, highlightthickness=0)
        vbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        vbar.pack(side="right", fill="y")

        inner = ttk.Frame(canvas)
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _sync_scrollregion(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _sync_width(event):
            canvas.itemconfigure(win_id, width=event.width)

        inner.bind("<Configure>", _sync_scrollregion)
        canvas.bind("<Configure>", _sync_width)

        def _on_mousewheel(event):
            delta = 0
            if getattr(event, "delta", 0):
                delta = -int(event.delta / 120)
            elif getattr(event, "num", 0) == 4:
                delta = -1
            elif getattr(event, "num", 0) == 5:
                delta = 1
            if not delta:
                return None

            def _yview_state(widget):
                if not hasattr(widget, "yview") or not hasattr(widget, "yview_scroll"):
                    return None
                try:
                    pos = widget.yview()
                except Exception:
                    return None
                if not isinstance(pos, (tuple, list)) or len(pos) < 2:
                    return None
                try:
                    first = float(pos[0])
                    last = float(pos[1])
                except Exception:
                    return None
                span = max(0.0, min(1.0, last) - max(0.0, first))
                scroll_range = max(0.0, 1.0 - span)
                return first, last, scroll_range

            def _can_scroll(first: float, last: float) -> bool:
                eps = 1e-9
                if delta < 0:
                    return first > eps
                return last < 1.0 - eps

            start_widget = event.widget
            chain = []
            w = start_widget
            depth = 0
            seen: set[str] = set()
            while w is not None:
                wid = str(w)
                if wid not in seen:
                    seen.add(wid)
                    chain.append((depth, w))
                depth += 1
                w = getattr(w, "master", None)

            candidates = []
            for depth, w in chain:
                state = _yview_state(w)
                if state is None:
                    continue
                first, last, scroll_range = state
                if scroll_range <= 1e-9:
                    continue
                if not _can_scroll(first, last):
                    continue
                # Prefer the closest (child-side) scrollable widget.
                candidates.append((depth, scroll_range, w))

            target = None
            if candidates:
                candidates.sort(key=lambda x: (x[0], x[1]))
                target = candidates[0][2]
            else:
                state = _yview_state(canvas)
                if state is not None and _can_scroll(state[0], state[1]):
                    target = canvas

            if target is None:
                return "break"
            try:
                target.yview_scroll(delta, "units")
            except Exception:
                try:
                    canvas.yview_scroll(delta, "units")
                except Exception:
                    pass
            return "break"

        def _bind_wheel(_event=None):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
            canvas.bind_all("<Button-4>", _on_mousewheel)
            canvas.bind_all("<Button-5>", _on_mousewheel)

        def _unbind_wheel(_event=None):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")

        inner.bind("<Enter>", _bind_wheel)
        inner.bind("<Leave>", _unbind_wheel)
        canvas.bind("<Enter>", _bind_wheel)
        canvas.bind("<Leave>", _unbind_wheel)
        return inner

    def _build_ui(self):
        pad = 8
        frm = ttk.Frame(self)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        topbar = ttk.Frame(frm)
        topbar.pack(fill="x", pady=(0, 6))
        self.btn_file_menu = ttk.Menubutton(topbar, text=self._t("file_menu", default="ファイル"))
        self.btn_file_menu.pack(side="left")
        self.menu_file = tk.Menu(self.btn_file_menu, tearoff=False)
        self.menu_file_recent_workspace = tk.Menu(self.menu_file, tearoff=False)
        self.menu_file.add_command(label=self._t("load_menu_item", default="読み込み..."), command=self._open_workspace_load_dialog)
        self.menu_file.add_command(label=self._t("create_menu_item", default="新規作成..."), command=self._open_deploy_translated_mod_dialog)
        self.menu_file.add_separator()
        self.menu_file.add_command(
            label=self._t("edit_save", default="編集保存"),
            accelerator="Ctrl+S",
            command=self.run_editor_save_targets,
        )
        self.menu_file.add_command(
            label=self._t("save", default="別名保存"),
            accelerator="Ctrl+Shift+S",
            command=self.run_editor_save_as_targets,
        )
        self.menu_file.add_separator()
        self.menu_file.add_command(label=self._t("memory_menu_item", default="TSV/TMX..."), command=self._open_memory_window)
        self.menu_file.add_command(label=self._t("preferences_menu_item", default="環境設定..."), command=self._open_preferences_window)
        self.menu_file.add_command(label=self._t("project_xml_edit_menu_item", default="project.xml編集..."), command=self._open_project_xml_editor_dialog)
        self.menu_file.add_command(label=self._t("loc2_output_menu_item", default="loc2出力..."), command=self._open_loc2_output_dialog)
        self.menu_file.add_cascade(label=self._t("recent_workspaces", default="最近の作業スペース"), menu=self.menu_file_recent_workspace)
        self.btn_file_menu.configure(menu=self.menu_file)
        self.btn_edit_menu = ttk.Menubutton(topbar, text=self._t("edit_menu", default="編集"))
        self.btn_edit_menu.pack(side="left", padx=(6, 0))
        self.menu_edit = tk.Menu(self.btn_edit_menu, tearoff=False)
        self.menu_edit.add_command(label=self._t("undo", default="Undo"), accelerator="Ctrl+Z", command=self.run_editor_undo)
        self.menu_edit.add_command(label=self._t("redo", default="Redo"), accelerator="Ctrl+Y", command=self.run_editor_redo)
        self.menu_edit.add_separator()
        self.menu_edit.add_command(
            label=self._t("editor_search_menu_item", default="検索..."),
            accelerator="Ctrl+F",
            command=self._editor_bulk_replace_in_targets,
        )
        self.menu_edit.add_command(label=self._t("edit_rules_menu_item", default="ルール編集..."), command=self._open_rule_edit_window)
        self.menu_edit.add_command(label=self._t("bulk_replace_menu_item", default="一括置換実行..."), command=self._open_rule_apply_window)
        self.menu_edit.add_command(label=self._t("open_rule_json_menu_item", default="ルールJSONを開く..."), command=self._open_rules_file_in_editor)
        self.menu_edit.add_command(label=self._t("recover_cdata_menu_item", default="CDATA復旧（未CDATAのみ）..."), command=self.run_recover_cdata)
        self.btn_edit_menu.configure(menu=self.menu_edit)
        self.btn_view_menu = ttk.Menubutton(topbar, text=self._t("view_menu", default="表示"))
        self.btn_view_menu.pack(side="left", padx=(6, 0))
        self.menu_view = tk.Menu(self.btn_view_menu, tearoff=False)
        self.menu_view.add_command(label=self._t("poc_compare_menu_item", default="PoC比較..."), command=self._open_poc_window)
        self.menu_view.add_separator()
        self.menu_view.add_command(
            label=self._t("open_darkest_dungeon_folder", default="DarkestDungeonフォルダを開く"),
            command=self._open_dd_root_folder,
            state="disabled",
        )
        self._menu_view_open_dd_root_idx = self.menu_view.index("end")
        self.menu_view.add_command(
            label=self._t("open_translation_mod", default="翻訳modを開く"),
            command=self._open_translated_mod_folder,
            state="disabled",
        )
        self._menu_view_open_translated_idx = self.menu_view.index("end")
        self.menu_view.add_command(
            label=self._t("open_source_mod", default="原語modを開く"),
            command=self._open_source_mod_folder,
            state="disabled",
        )
        self._menu_view_open_source_idx = self.menu_view.index("end")
        self.menu_view.add_separator()
        self.menu_view.add_command(
            label=self._t("shortcuts_help_menu_item", default="Keyboard Shortcuts..."),
            accelerator="F1",
            command=self._show_shortcuts_help,
        )
        self.btn_view_menu.configure(menu=self.menu_view)
        self.var_dd_root.trace_add("write", self._refresh_view_menu_mod_actions)
        self.var_translated_mod_dir.trace_add("write", self._refresh_view_menu_mod_actions)
        self.var_source_mod_dir.trace_add("write", self._refresh_view_menu_mod_actions)
        self._refresh_view_menu_mod_actions()

        self.notebook = ttk.Notebook(frm)
        self.notebook.pack(fill="both", expand=True, pady=(0, 10))
        self.tab_translate_editor = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_translate_editor, text=self._t("translate_editor_tab", default="translateEditor"))
        self.frm_translate_editor_scroll = self._build_scrollable_tab(self.tab_translate_editor)
        self._build_translate_editor_tab(self.frm_translate_editor_scroll, pad)
        # Keep legacy XML tool widgets initialized for compatibility, but do not expose the tab.
        self.tab_xml = ttk.Frame(frm)
        self._build_xml_tool_tab(self.tab_xml, pad)
        # Build detached tools once so bindings/state work even before opening each window.
        self._ensure_memory_window()
        self.memory_window.withdraw()
        self._ensure_preferences_window()
        self.preferences_window.withdraw()
        self._ensure_rule_edit_window()
        self.rule_edit_window.withdraw()
        self._ensure_rule_apply_window()
        self.rule_apply_window.withdraw()
        self._ensure_poc_window()
        self.poc_window.withdraw()
        self._open_translate_editor_tab()

        self.log_box = ttk.LabelFrame(frm, text=self._t("log_label", default="ログ"))
        self.log_box.pack(fill="both", expand=True, pady=(0, 8))
        self._log_visible = True
        hdr = ttk.Frame(self.log_box)
        hdr.pack(fill="x", padx=8, pady=(6, 0))
        self.var_log_toggle = tk.StringVar(value=self._t("hide_log_button", default="ログを閉じる"))
        self.btn_log_toggle = ttk.Button(
            hdr,
            textvariable=self.var_log_toggle,
            command=self._toggle_log_panel,
            width=12,
        )
        self.btn_log_toggle.pack(side="right")
        self.frm_log_body = ttk.Frame(self.log_box)
        self.frm_log_body.pack(fill="both", expand=True, padx=8, pady=8)
        self.txt = tk.Text(self.frm_log_body, wrap="word", height=12)
        self.txt.pack(fill="both", expand=True)

        self.run_box = ttk.Frame(frm)
        self.run_box.pack(fill="x")
        self.var_status = tk.StringVar(value=self._t("status_idle", default="待機中"))
        ttk.Label(self.run_box, textvariable=self.var_status).pack(side="left")
        self.pbar = ttk.Progressbar(self.run_box, orient="horizontal", length=360, mode="determinate")
        self.pbar.pack(side="right", fill="x", expand=False)

        self.frm_log_collapsed = ttk.Frame(frm)
        self.btn_log_collapsed = ttk.Button(
            self.frm_log_collapsed,
            textvariable=self.var_log_toggle,
            command=self._toggle_log_panel,
            width=14,
            takefocus=True,
        )
        self.btn_log_collapsed.pack(side="right", anchor="se")

        self._disable_widgets = [
            self.btn_file_menu,
            self.btn_edit_menu,
            self.btn_view_menu,
            self.notebook,
            self.btn_target,
            self.btn_source,
            self.btn_out,
            self.btn_keys,
            self.btn_report,
            self.btn_fill,
            self.btn_common,
            self.btn_comment,
            self.btn_update,
            self.rb_in,
            self.rb_out,
            self.cmb_mp,
            self.chk_cdata,
            self.chk_report,
            self.ent_storage_root,
            self.btn_storage_root,
            self.btn_storage_root_save,
            self.btn_dd_root,
            self.btn_translated_mod,
            self.btn_source_mod,
            self.cmb_hist_dd_root,
            self.cmb_hist_translated_mod,
            self.cmb_hist_source_mod,
            self.cmb_mod_cache,
            self.btn_mod_cache_apply,
            self.btn_te_load_folders,
            self.rb_te_mode_all,
            self.rb_te_mode_individual,
            self.cmb_te_target_xml,
            self.cmb_te_source_xml,
            self.cmb_te_target_lang,
            self.cmb_te_source_lang,
            self.ent_editor_filter,
            self.btn_editor_load,
            self.tv_editor,
            self.txt_editor_source,
            self.txt_editor_body,
            self.btn_rules_file,
            self.cmb_hist_rules_file,
            self.btn_rules_open,
            self.btn_term_init,
            self.ent_term_search,
            self.cmb_term_hits,
            self.ent_term_source,
            self.ent_term_target,
            self.chk_term_ignore_case,
            self.btn_term_upsert,
            self.btn_term_upsert_generic,
            self.ent_rules_apply_file,
            self.btn_rules_apply_file,
            self.btn_rules_apply_open,
            self.cmb_hist_rules_apply_file,
            self.btn_rule_preview,
            self.btn_rule_apply,
            self.cmb_mt_provider,
            self.ent_mt_api_key,
            self.ent_mt_model,
            self.ent_mt_base_url,
            self.ent_mt_limit,
            self.chk_mt_overwrite,
            self.btn_mt_save,
            self.btn_mt_test,
            self.cmb_ui_lang,
            self.btn_ui_lang_save,
            self.ent_editor_fuzzy_threshold,
            self.btn_search_opt_save,
            self.ent_autocp_timeout_sec,
            self.chk_autocp_keep_colours,
            self.btn_autocp_opt_save,
            self.ent_poc_filter,
            self.ent_poc_view_limit,
            self.ent_poc_bench_rows,
            self.btn_poc_load,
            self.btn_poc_bench,
            self.tv_poc_compare,
            self.btn_mem_translated_mod,
            self.btn_mem_source_mod,
            self.cmb_hist_mem_translated_mod,
            self.cmb_hist_mem_source_mod,
            self.btn_mem_load,
            self.ent_mem_xml_search,
            self.cmb_mem_xml,
            self.ent_mem_source_lang,
            self.ent_mem_out,
            self.btn_mem_out,
            self.btn_mem_export,
        ]

        self._refresh_history_widgets()
        self._sync_memory_output_ext()
        self._refresh_out_state()
        self._refresh_report_state()
        self._refresh_term_hits()
        self._log(self._t("ready_run_task_log", default="準備OK！ 処理を実行してね。\n"))
        self._dnd_bind_if_available()
