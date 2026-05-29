from __future__ import annotations

import tkinter as tk
from typing import Dict, List, Tuple

from .path_history import PathHistoryManager


def init_app_state(app) -> None:
    """Initialize tkinter variables and runtime state fields for App."""

    # XML tool inputs.
    app.var_target_file = tk.StringVar()
    app.var_source_file = tk.StringVar()
    app.var_target_lang = tk.StringVar(value="japanese")
    app.var_source_lang = tk.StringVar(value="english")
    app.var_out_mode = tk.StringVar(value="inplace")
    app.var_out_file = tk.StringVar(value="out.string_table.xml")
    app.var_out_keys = tk.StringVar(value="common_keys.txt")
    app.var_make_report = tk.BooleanVar(value=True)
    app.var_report_file = tk.StringVar(value="fill_report.txt")
    app.var_mismatch_policy = tk.StringVar(value="min")
    app.var_wrap_cdata = tk.BooleanVar(value=True)

    # Shared and translateEditor inputs.
    app.var_dd_root = tk.StringVar()
    app.var_translated_mod_dir = tk.StringVar()
    app.var_source_mod_dir = tk.StringVar()
    app.var_compare_filter = tk.StringVar()
    app.var_compare_show_file_always = tk.BooleanVar(value=False)
    app.var_te_auto_all_xml = tk.BooleanVar(value=True)
    app.var_te_xml_mode = tk.StringVar(value="all")
    app.var_editor_filter = tk.StringVar()
    app.var_editor_status = tk.StringVar()
    app.var_editor_detail = tk.StringVar()
    app.var_editor_progress = tk.StringVar(value="")
    app.var_editor_source_header = tk.StringVar(value="-")
    app.var_te_xml_search = tk.StringVar()
    app.var_te_xml_name = tk.StringVar()
    app.var_te_target_xml_name = tk.StringVar()
    app.var_te_source_xml_name = tk.StringVar()
    app.var_te_folder_status = tk.StringVar()
    app.var_loc2_prefix = tk.StringVar()
    app.var_mod_cache_selected = tk.StringVar()
    app.var_poc_filter = tk.StringVar()
    app.var_poc_status = tk.StringVar()
    app.var_poc_view_limit = tk.StringVar(value="3000")
    app.var_poc_bench_rows = tk.StringVar(value="100000")

    # Glossary/term settings.
    app.var_rules_file = tk.StringVar(value="translate_rules.json")
    app.var_generic_rules_file = tk.StringVar(value="translate_rules.json")
    app.var_term_search = tk.StringVar()
    app.var_term_selected = tk.StringVar()
    app.var_term_source = tk.StringVar()
    app.var_term_target = tk.StringVar()
    app.var_term_ignore_case = tk.BooleanVar(value=False)
    app.var_term_status = tk.StringVar()

    # Machine translation options.
    app.var_mt_provider = tk.StringVar(value="mock")
    app.var_mt_api_key = tk.StringVar()
    app.var_mt_model = tk.StringVar(value="gpt-4o-mini")
    app.var_mt_base_url = tk.StringVar()
    app.var_mt_limit = tk.StringVar(value="100")
    app.var_mt_overwrite_non_empty = tk.BooleanVar(value=False)
    app.var_ui_lang = tk.StringVar(value="ja")
    app.var_editor_fuzzy_threshold = tk.StringVar(value="72")
    app.var_autocp_timeout_sec = tk.StringVar(value="180")
    app.var_autocp_keep_injected_colours = tk.BooleanVar(value=True)
    app.var_storage_root = tk.StringVar()

    # TSV/TMX export tab options.
    app.var_mem_translated_mod_dir = tk.StringVar()
    app.var_mem_source_mod_dir = tk.StringVar()
    app.var_mem_xml_search = tk.StringVar()
    app.var_mem_xml_name = tk.StringVar()
    app.var_mem_status = tk.StringVar()
    app.var_mem_format = tk.StringVar(value="tsv")
    app.var_mem_scope = tk.StringVar(value="selected")
    app.var_mem_source_lang = tk.StringVar(value="en")
    app.var_mem_out_file = tk.StringVar(value="translations.tsv")

    # Runtime state.
    app._settings: Dict[str, object] = {}
    app._cached_rules = []
    app._term_hits = []
    app._compare_rows_all: List[object] = []
    app._compare_context_iid = ""
    app._compare_context_col = "#1"
    app._editor_skip_data: Dict = {"sids": {}, "texts": set()}  # mod-level skip: sids={xml_path: set(sids)}, texts=set
    app._editor_rows_all = []
    app._editor_dirty_values: Dict[str, str] = {}
    app._editor_original_values: Dict[str, str] = {}
    app._editor_key_order_by_xml: Dict[str, List[str]] = {}
    app._editor_tgt_to_src_info: Dict[str, Tuple] = {}
    app._editor_iid_to_key: Dict[str, str] = {}
    app._editor_edit_iid = ""
    app._editor_edit_col = ""
    app.ent_editor_inline = None
    app._editor_undo_stack: List[Tuple[str, str, str]] = []
    app._editor_redo_stack: List[Tuple[str, str, str]] = []
    app._editor_selected_key = ""
    app._editor_suppress_select_event = False
    app._editor_suspend_auto_apply = False
    app._editor_auto_apply_job = None
    app._editor_context_iid = ""
    app._editor_context_col = "#1"
    app._rules_scope_edit = "mod"
    app._rules_scope_apply = "mod"
    app._rules_scope_current = "mod"
    app._te_xml_all: List[str] = []
    app._te_xml_filtered: List[str] = []
    app._te_target_xml_all: List[str] = []
    app._te_source_xml_all: List[str] = []
    app._te_loaded_translated_mod = ""
    app._te_loaded_source_mod = ""
    app._mem_xml_all: List[str] = []
    app._mod_pair_cache: List[Dict[str, str]] = []
    app._mod_cache_label_to_index: Dict[str, int] = {}
    app._rules_cache_entries: List[Dict[str, object]] = []
    app._poc_rows_all: List[object] = []
    app._path_history = PathHistoryManager()


def localize_app_state(app) -> None:
    """Apply localized defaults after the UI catalog is loaded."""

    app.var_editor_status.set(app._t("not_loaded_status", default="未読込"))
    app.var_editor_detail.set(app._t("none_selected_status", default="選択なし"))
    app.var_te_folder_status.set(app._t("not_loaded_status", default="未読込"))
    app.var_poc_status.set(app._t("not_loaded_status", default="未読込"))
    app.var_term_status.set(app._t("not_loaded_status", default="未読込"))
    app.var_mem_status.set(app._t("not_loaded_status", default="未読込"))
