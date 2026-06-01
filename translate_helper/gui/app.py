
import json
import os
import queue
import re
import shutil
import threading
import time
import urllib.parse
import webbrowser
import xml.etree.ElementTree as ET
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from lxml import etree as LET

from ..core import RAPIDFUZZ_AVAILABLE, best_text_score, filter_strings
from ..core.i18n import load_ui_catalog
from ..core.app_paths import mod_pair_cache_file_path, rules_cache_file_path
from ..core.xml import find_language, iter_entries_with_id, load_tree, write_tree
from ..operations import (
    do_comment,
    do_common,
    do_fill_source_order_with_report,
    do_update,
    insert_missing_target_entries,
)
from ..translate_editor import (
    DEFAULT_GLOSSARY_FILE_NAME,
    MTProviderConfig,
    RuleDefinition,
    apply_machine_translation_to_target,
    apply_rules_to_target_xml,
    build_compare_rows,
    collect_memory_rows_from_mod_pair,
    ensure_glossary_json,
    load_rule_definitions_from_json,
    preview_rules_on_target_xml,
    recover_missing_cdata_in_target_xml,
    resolve_glossary_json_path,
    run_translate_editor_autocp,
    test_mt_provider_translation,
    upsert_glossary_term,
    write_memory_tmx,
    write_memory_tsv,
)
from ..ui_poc.benchmark import run_compare_benchmark
from ..ui_poc.compare_data import collect_compare_rows_from_mods, filter_rows as filter_poc_rows
from .app_state import init_app_state, localize_app_state
from .autocomplete import AutocompleteEntry, build_editor_filter_suggestions
from .dnd import DND_AVAILABLE, DndApp, DropBinding, bind_path_drops
from .mixins import (
    CompareMixin,
    DetachedWindowsMixin,
    EditorIOMixin,
    EditorMixin,
    RulesMixin,
    RunOpsMixin,
    SettingsPathMixin,
    UiBuildMixin,
    WorkspaceMixin,
)
from .validators import localize_validation_error, validate_localization_xml_dir

class App(RunOpsMixin, EditorIOMixin, EditorMixin, UiBuildMixin, CompareMixin, RulesMixin, WorkspaceMixin, SettingsPathMixin, DetachedWindowsMixin, DndApp):
    _MT_ENV_KEYS: dict[str, str] = {
        "openai": "OPENAI_API_KEY",
        "deepl": "DEEPL_API_KEY",
        "gas": "GAS_API_TOKEN",
    }
    _EDITOR_FUZZY_THRESHOLD = 72.0
    _MEM_XML_FUZZY_THRESHOLD = 68.0
    _AUTOCP_TIMEOUT_DEFAULT_SEC = 180
    _MOD_PAIR_CACHE_MAX_ITEMS = 30
    _RECENT_WORKSPACES_MAX_ITEMS = 5
    _RULES_CACHE_MAX_ITEMS = 60

    def _t(self, text: str, default: str | None = None, **kwargs) -> str:
        catalog = getattr(self, "_ui_catalog", {})
        fallback = text if default is None else default
        out = str(catalog.get(text, fallback))
        if kwargs:
            try:
                return out.format(**kwargs)
            except Exception:
                return out
        return out

    @staticmethod
    def _extract_xml_hint_from_error(message: str) -> tuple[Path | None, int | None]:
        text = str(message or "")
        m_path = re.search(r"hint_xml=([^\r\n]+)", text)
        if not m_path:
            return None, None
        raw = str(m_path.group(1) or "").strip()
        if not raw:
            return None, None
        p = Path(raw).expanduser().resolve()
        if not p.exists():
            return None, None
        m_line = re.search(r"hint_line=(\d+)", text)
        line_no: int | None = None
        if m_line:
            try:
                n = int(m_line.group(1))
                if n > 0:
                    line_no = n
            except Exception:
                line_no = None
        return p, line_no

    def _editor_fuzzy_threshold_value(self) -> float:
        try:
            v = float(self.var_editor_fuzzy_threshold.get().strip())
        except Exception:
            v = float(self._EDITOR_FUZZY_THRESHOLD)
        if v < 0:
            return 0.0
        if v > 100:
            return 100.0
        return v

    def _autocp_timeout_sec_value(self) -> int | None:
        text = self.var_autocp_timeout_sec.get().strip()
        if not text:
            text = str(self._AUTOCP_TIMEOUT_DEFAULT_SEC)
        try:
            value = int(float(text))
        except Exception:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("autocp_timeout_sec_please_set", default="AutoCp timeout は整数秒で指定してください。"))
            return None
        if value < 1:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("autocp_timeout_1_sec_please_set", default="AutoCp timeout は1秒以上を指定してください。"))
            return None
        self.var_autocp_timeout_sec.set(str(value))
        return value

    @staticmethod
    def _sanitize_loc2_prefix(value: str) -> str:
        prefix = str(value or "").strip()
        if not prefix:
            return ""
        for ch in '\\/:*?"<>|':
            prefix = prefix.replace(ch, "_")
        return prefix.strip()

    @classmethod
    def _loc2_lang_tokens(cls, lang_id: str) -> list[str]:
        base = str(lang_id or "").strip().lower()
        aliases: dict[str, list[str]] = {
            "japanese": ["japanese", "ja", "jp"],
            "ja": ["japanese", "ja", "jp"],
            "jp": ["japanese", "jp", "ja"],
            "english": ["english", "en"],
            "en": ["english", "en"],
            "french": ["french", "fr"],
            "fr": ["french", "fr"],
            "spanish": ["spanish", "es"],
            "es": ["spanish", "es"],
            "koreana": ["koreana", "ko", "kr", "korean"],
            "ko": ["koreana", "ko", "kr", "korean"],
            "kr": ["koreana", "kr", "ko", "korean"],
            "korean": ["koreana", "korean", "ko", "kr"],
            "tchinese": ["tchinese", "zh-tw", "zh_tw"],
            "zh-tw": ["tchinese", "zh-tw", "zh_tw"],
            "zh_tw": ["tchinese", "zh_tw", "zh-tw"],
            "schinese": ["schinese", "zh-cn", "zh_cn"],
            "zh-cn": ["schinese", "zh-cn", "zh_cn"],
            "zh_cn": ["schinese", "zh_cn", "zh-cn"],
        }
        out: list[str] = []
        for token in aliases.get(base, [base or "japanese"]):
            t = str(token or "").strip().lower()
            if t and t not in out:
                out.append(t)
        return out or ["japanese"]

    @classmethod
    def _loc2_primary_token(cls, lang_id: str) -> str:
        tokens = cls._loc2_lang_tokens(lang_id)
        return tokens[0] if tokens else "japanese"

    @classmethod
    def _loc2_output_name_from_prefix(cls, prefix: str, target_lang: str) -> str:
        clean = cls._sanitize_loc2_prefix(prefix)
        loc2_lang = cls._loc2_primary_token(target_lang)
        if not clean:
            return f"{loc2_lang}.loc2"
        if clean.lower().endswith(".loc2"):
            return clean
        return f"{clean}_{loc2_lang}.loc2"

    @classmethod
    def _detect_loc2_prefix_from_mod(cls, mod_dir: str, lang_id: str) -> str | None:
        if not mod_dir:
            return None
        loc_dir = (Path(mod_dir).expanduser().resolve() / "localization").resolve()
        if not loc_dir.exists() or not loc_dir.is_dir():
            return None

        tokens = cls._loc2_lang_tokens(lang_id)
        token_set = set(tokens)
        loc2_files = sorted([p for p in loc_dir.glob("*.loc2") if p.is_file()], key=lambda p: p.name.lower())
        if not loc2_files:
            return None

        # Exact match: <lang>.loc2 -> empty prefix.
        for p in loc2_files:
            stem = p.stem.strip().lower()
            if stem in token_set:
                return ""

        # Prefixed match: <prefix>_<lang>.loc2 -> prefix.
        for p in loc2_files:
            stem = p.stem.strip()
            stem_l = stem.lower()
            for token in tokens:
                suffix = f"_{token}"
                if stem_l.endswith(suffix):
                    prefix = stem[: -len(suffix)]
                    return prefix
        return None

    def _auto_loc2_prefix_for_dialog(self) -> tuple[str | None, str]:
        target_lang = self.var_target_lang.get().strip() or "japanese"
        source_lang = self.var_source_lang.get().strip() or "english"
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()

        p = self._detect_loc2_prefix_from_mod(translated_mod, target_lang)
        if p is not None:
            return p, "translated_target"

        p = self._detect_loc2_prefix_from_mod(source_mod, source_lang)
        if p is not None:
            return p, "source_source"
        return None, "none"

    @staticmethod
    def _read_project_title_from_mod(source_mod_dir: str) -> str:
        p = (Path(source_mod_dir) / "project.xml").resolve()
        if not p.exists():
            return ""
        try:
            root = ET.fromstring(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            return ""
        title_el = root.find("./Title")
        if title_el is None:
            return ""
        return str(title_el.text or "").strip()

    @staticmethod
    def _mod_pair_cache_key(translated_mod_dir: str, source_mod_dir: str) -> str:
        try:
            tgt = str(Path(translated_mod_dir).resolve())
        except Exception:
            tgt = str(translated_mod_dir).strip()
        try:
            src = str(Path(source_mod_dir).resolve())
        except Exception:
            src = str(source_mod_dir).strip()
        return f"{src}||{tgt}"

    def _cache_entry_label(self, entry: dict[str, str]) -> str:
        title = str(entry.get("title", "")).strip()
        source_mod_dir = str(entry.get("source_mod_dir", "")).strip()
        if not title:
            try:
                title = Path(source_mod_dir).name
            except Exception:
                title = source_mod_dir or "(unknown)"
        return title

    def _load_mod_pair_cache_from_storage(self) -> None:
        raw = None
        cache_file = mod_pair_cache_file_path()
        if cache_file.exists():
            try:
                raw_obj = json.loads(cache_file.read_text(encoding="utf-8"))
                if isinstance(raw_obj, list):
                    raw = raw_obj
            except Exception:
                raw = []
        migrated_from_settings = False
        if raw is None:
            legacy = self._settings.get("mod_pair_cache", [])
            if isinstance(legacy, list):
                raw = legacy
                migrated_from_settings = True
            else:
                raw = []
        items: list[dict[str, str]] = []
        seen: set[str] = set()
        if isinstance(raw, list):
            for obj in raw:
                if not isinstance(obj, dict):
                    continue
                translated_mod_dir = str(obj.get("translated_mod_dir", "")).strip()
                source_mod_dir = str(obj.get("source_mod_dir", "")).strip()
                if not translated_mod_dir or not source_mod_dir:
                    continue
                key = self._mod_pair_cache_key(translated_mod_dir, source_mod_dir)
                if key in seen:
                    continue
                seen.add(key)
                items.append(
                    {
                        "key": key,
                        "title": str(obj.get("title", "")).strip(),
                        "translated_mod_dir": translated_mod_dir,
                        "source_mod_dir": source_mod_dir,
                        "loc2_prefix": self._sanitize_loc2_prefix(str(obj.get("loc2_prefix", ""))),
                    }
                )
                if len(items) >= self._MOD_PAIR_CACHE_MAX_ITEMS:
                    break
        self._mod_pair_cache = items
        if migrated_from_settings and items:
            self._save_mod_pair_cache_to_storage()

    def _save_mod_pair_cache_to_storage(self) -> None:
        cache_file = mod_pair_cache_file_path()
        data = [
            {
                "title": str(item.get("title", "")).strip(),
                "translated_mod_dir": str(item.get("translated_mod_dir", "")).strip(),
                "source_mod_dir": str(item.get("source_mod_dir", "")).strip(),
                "loc2_prefix": self._sanitize_loc2_prefix(str(item.get("loc2_prefix", ""))),
            }
            for item in self._mod_pair_cache[: self._MOD_PAIR_CACHE_MAX_ITEMS]
        ]
        cache_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _rules_signature(path: Path) -> str:
        st = path.stat()
        return f"{st.st_mtime_ns}:{st.st_size}"

    @staticmethod
    def _serialize_rule_definitions(rules: list[RuleDefinition]) -> list[dict[str, object]]:
        return [
            {
                "pattern": r.pattern,
                "replacement": r.replacement,
                "mode": r.mode,
                "ignore_case": bool(r.ignore_case),
            }
            for r in rules
        ]

    @staticmethod
    def _deserialize_rule_definitions(raw_rules: object) -> list[RuleDefinition]:
        out: list[RuleDefinition] = []
        if not isinstance(raw_rules, list):
            return out
        for item in raw_rules:
            if not isinstance(item, dict):
                continue
            pattern = str(item.get("pattern", ""))
            if not pattern:
                continue
            mode = str(item.get("mode", "plain")).strip().lower()
            if mode not in ("plain", "regex"):
                continue
            out.append(
                RuleDefinition(
                    pattern=pattern,
                    replacement=str(item.get("replacement", "")),
                    mode=mode,
                    ignore_case=bool(item.get("ignore_case", False)),
                )
            )
        return out

    def _load_rules_cache_from_storage(self) -> None:
        cache_file = rules_cache_file_path()
        self._rules_cache_entries = []
        if not cache_file.exists():
            return
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            return
        raw_entries = data.get("entries", []) if isinstance(data, dict) else data
        if not isinstance(raw_entries, list):
            return
        entries: list[dict[str, object]] = []
        for item in raw_entries:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path", "")).strip()
            sig = str(item.get("sig", "")).strip()
            rules = item.get("rules", [])
            if not path or not sig or not isinstance(rules, list):
                continue
            entries.append({"path": path, "sig": sig, "rules": rules, "ts": item.get("ts", 0)})
            if len(entries) >= self._RULES_CACHE_MAX_ITEMS:
                break
        self._rules_cache_entries = entries

    def _save_rules_cache_to_storage(self) -> None:
        cache_file = rules_cache_file_path()
        data = {"entries": self._rules_cache_entries[: self._RULES_CACHE_MAX_ITEMS]}
        cache_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _get_cached_rules_for_path(self, path: str) -> list[RuleDefinition | None]:
        p = Path(path).resolve()
        if not p.exists():
            return None
        sig = self._rules_signature(p)
        p_text = str(p)
        for i, item in enumerate(self._rules_cache_entries):
            if str(item.get("path", "")).strip() == p_text:
                if str(item.get("sig", "")) != sig:
                    self._rules_cache_entries.pop(i)
                    self._save_rules_cache_to_storage()
                    return None
                rules = self._deserialize_rule_definitions(item.get("rules", []))
                if not rules:
                    return None
                # Move hit entry to front to keep LRU-ish ordering.
                self._rules_cache_entries.pop(i)
                item["ts"] = int(time.time())
                self._rules_cache_entries.insert(0, item)
                self._save_rules_cache_to_storage()
                return rules
        return None

    def _cache_rules_for_path(self, path: str, rules: list[RuleDefinition]) -> None:
        p = Path(path).resolve()
        if not p.exists():
            return
        entry = {
            "path": str(p),
            "sig": self._rules_signature(p),
            "rules": self._serialize_rule_definitions(rules),
            "ts": int(time.time()),
        }
        filtered = [e for e in self._rules_cache_entries if str(e.get("path", "")).strip() != str(p)]
        filtered.insert(0, entry)
        self._rules_cache_entries = filtered[: self._RULES_CACHE_MAX_ITEMS]
        self._save_rules_cache_to_storage()

    def __init__(self):
        super().__init__()
        self.title(self._t("dd_string_table_xml_tool", default="DD string_table.xml ツール"))
        self.geometry("1140x780")
        self.minsize(980, 700)

        self._worker_running = False
        self._worker_started_at = 0.0
        self._worker_status_text = ""
        self._ui_queue: "queue.Queue[tuple]" = queue.Queue()
        # Keep variable/state initialization in a dedicated module so App stays maintainable.
        init_app_state(self)
        self._load_settings()
        self._ui_catalog = load_ui_catalog(str(self._settings.get("ui_lang", "ja")))
        localize_app_state(self)
        self.title(self._t("dd_string_table_xml_tool", default="DD string_table.xml ツール"))
        self._load_mod_pair_cache_from_storage()
        self._load_rules_cache_from_storage()

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_main_window_close)
        self._bind_main_shortcuts()
        self._sync_mt_provider_inputs()
        if RAPIDFUZZ_AVAILABLE:
            self._log("[search] rapidfuzz enabled\n")
        else:
            self._log("[search] rapidfuzz not found -> substring mode\n")
        self._poll_queue()

    def _log(self, s: str):
        self.txt.insert("end", s)
        self.txt.see("end")

    def _toggle_log_panel(self) -> None:
        if not hasattr(self, "log_box"):
            return
        if getattr(self, "_log_visible", True):
            self.log_box.pack_forget()
            if hasattr(self, "frm_log_collapsed"):
                self.frm_log_collapsed.pack(side="bottom", fill="x", pady=(2, 0))
                self.frm_log_collapsed.lift()
            if hasattr(self, "run_box"):
                self.run_box.pack_forget()
                self.run_box.pack(fill="x")
            self.var_log_toggle.set(self._t("show_log_button", default="ログを開く"))
            self._log_visible = False
            return
        if hasattr(self, "frm_log_collapsed"):
            self.frm_log_collapsed.pack_forget()
        self.log_box.pack(fill="both", expand=True, pady=(0, 8))
        if hasattr(self, "run_box"):
            self.run_box.pack_forget()
            self.run_box.pack(fill="x")
        self.var_log_toggle.set(self._t("hide_log_button", default="ログを閉じる"))
        self._log_visible = True

    def _show_shortcuts_help(self) -> None:
        messagebox.showinfo(
            self._t("shortcuts_help_title", default="Keyboard Shortcuts"),
            self._t(
                "shortcuts_help_body",
                default=(
                    "F1  Help\n"
                    "F5  Reload translateEditor folders\n"
                    "F6  Run compare\n"
                    "F7  Run AutoCp\n"
                    "F8  Export TSV/TMX\n"
                    "Alt+M  Machine translate current row\n"
                    "Alt+G  Open current row in Google Translate\n"
                    "Ctrl+Shift+M  Machine translate all targets\n"
                    "Ctrl+S / Ctrl+Shift+S  Save / Save As\n"
                    "Ctrl+Z / Ctrl+Y  Undo / Redo\n"
                    "Ctrl+F / Ctrl+H  Filter / Bulk Replace\n"
                    "Ctrl+Enter  Apply current edit\n"
                    "Ctrl+Shift+C / Ctrl+Shift+V  TSV copy / paste"
                ),
            ),
        )

    def _on_main_window_close(self) -> None:
        if not self._confirm_editor_unsaved_changes(for_close=True):
            return
        self.destroy()

    def _is_main_window_shortcut_event(self, event) -> bool:
        widget = getattr(event, "widget", None)
        if widget is None or not hasattr(widget, "winfo_toplevel"):
            return True
        try:
            return widget.winfo_toplevel() == self
        except Exception:
            return True

    def _run_main_shortcut(self, event, action) -> str | None:
        if not self._is_main_window_shortcut_event(event):
            return None
        action()
        return "break"

    def _bind_main_shortcuts(self) -> None:
        self.bind("<F1>", lambda e: self._run_main_shortcut(e, self._show_shortcuts_help))
        self.bind("<F5>", lambda e: self._run_main_shortcut(e, self._load_translate_editor_folders))
        self.bind("<F6>", lambda e: self._run_main_shortcut(e, self.run_translate_compare))
        self.bind("<F7>", lambda e: self._run_main_shortcut(e, self.run_autocp))
        self.bind("<F8>", lambda e: self._run_main_shortcut(e, self.run_export_memory))
        self.bind("<Alt-m>", lambda e: self._run_main_shortcut(e, self._run_mt_popup_for_current_row))
        self.bind("<Alt-M>", lambda e: self._run_main_shortcut(e, self._run_mt_popup_for_current_row))
        self.bind("<Alt-g>", lambda e: self._run_main_shortcut(e, self._open_google_translate_for_current_row))
        self.bind("<Alt-G>", lambda e: self._run_main_shortcut(e, self._open_google_translate_for_current_row))
        self.bind("<Control-f>", lambda e: self._run_main_shortcut(e, self._on_editor_ctrl_f))
        self.bind("<Control-F>", lambda e: self._run_main_shortcut(e, self._on_editor_ctrl_f))
        self.bind("<Control-h>", lambda e: self._run_main_shortcut(e, self._on_editor_ctrl_h))
        self.bind("<Control-H>", lambda e: self._run_main_shortcut(e, self._on_editor_ctrl_h))
        self.bind("<Control-l>", lambda e: self._run_main_shortcut(e, self._on_editor_ctrl_l))
        self.bind("<Control-L>", lambda e: self._run_main_shortcut(e, self._on_editor_ctrl_l))
        self.bind(
            "<Control-Shift-KeyPress-M>",
            lambda e: self._run_main_shortcut(e, self.run_machine_translate),
        )

    def _set_busy(self, busy: bool, status: str = ""):
        self._worker_running = busy
        if busy:
            self._worker_started_at = time.perf_counter()
            self._worker_status_text = status or self._t("status_processing", default="処理中...")
        else:
            self._worker_started_at = 0.0
            self._worker_status_text = ""
        state = "disabled" if busy else "normal"
        for widget in self._disable_widgets:
            try:
                widget.configure(state=state)
            except Exception:
                pass
        if busy:
            self.pbar.start(10)
        else:
            self.pbar.stop()
            self.pbar.configure(mode="determinate", value=0, maximum=100)
        if busy:
            self.var_status.set(f"{self._worker_status_text} ({self._t('elapsed_label', default='経過')} 0.0s)")
        else:
            self.var_status.set(status or self._t("status_idle", default="待機中"))

    def _poll_queue(self):
        try:
            while True:
                item = self._ui_queue.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._log(item[1])
                elif kind == "progress":
                    done, total, msg = item[1], item[2], item[3]
                    if total > 0:
                        self.pbar.configure(mode="determinate", maximum=total)
                        self.pbar["value"] = done
                    self._worker_status_text = str(msg or self._t("status_processing", default="処理中..."))
                elif kind == "done":
                    self._set_busy(False, self._t("status_idle", default="待機中"))
                elif kind == "error":
                    self._set_busy(False, self._t("status_idle", default="待機中"))
                    err_obj = item[1]
                    err_text = (
                        localize_validation_error(err_obj, self._t)
                        if isinstance(err_obj, Exception)
                        else str(err_obj or "")
                    )
                    messagebox.showerror(self._t("error_msg", default="エラー"), err_text)
                    hint_path, hint_line = self._extract_xml_hint_from_error(err_text)
                    if hint_path is not None:
                        q = self._t("xml", default="原因候補のXMLを開きますか？")
                        if hint_line:
                            q = f"{q}\n{hint_path}:{hint_line}"
                        else:
                            q = f"{q}\n{hint_path}"
                        if messagebox.askyesno(self._t("confirm_msg", default="確認"), q):
                            try:
                                if hasattr(os, "startfile"):
                                    os.startfile(str(hint_path))  # type: ignore[attr-defined]
                            except Exception as e:
                                messagebox.showerror(
                                    self._t("error_msg", default="エラー"),
                                    f"{self._t('xml_open_failed', default='XMLを開けませんでした:')}\n{e}",
                                )
                elif kind == "editor_apply_row_mt":
                    key, translated, sid, occ, provider = item[1], item[2], item[3], item[4], item[5]
                    self._apply_editor_value(
                        key,
                        str(translated),
                        record_history=True,
                        clear_redo=True,
                    )
                    self._editor_selected_key = str(key)
                    if not self._refresh_editor_row_or_preview(str(key)):
                        self._refresh_editor_preview()
                    self._focus_editor_row_by_key(str(key))
                    self._sync_editor_text_from_selected()
                    self._log(f"[mt-row] applied: {sid}#{occ} ({provider})\n")
                elif kind == "editor_apply_batch_mt":
                    results, provider = item[1], item[2]
                    self._apply_editor_mt_batch(list(results), str(provider))
                elif kind == "deploy_open_mods":
                    self._open_mod_folder(str(item[1]), "DD/mods")
                elif kind == "deploy_autoload_workspace":
                    translated_mod = str(item[1] or "").strip()
                    source_mod = str(item[2] or "").strip() if len(item) >= 3 else ""
                    if translated_mod:
                        self._open_translate_editor_tab()
                        self._set_path_with_history(
                            "translated_mod",
                            self.var_translated_mod_dir,
                            translated_mod,
                            save=False,
                        )
                        if source_mod:
                            self._set_path_with_history(
                                "source_mod",
                                self.var_source_mod_dir,
                                source_mod,
                                save=False,
                            )
                        self._save_settings()
                        if source_mod:
                            try:
                                self._load_translate_editor_folders()
                            except Exception as e:
                                self._log(f"[deploy-mod] auto-load failed: {e}\n")
                        self._log(
                            f"[deploy-mod] auto-load in-app editor: target={translated_mod}"
                            f"{', source=' + source_mod if source_mod else ''}\n"
                        )
        except queue.Empty:
            pass
        if self._worker_running:
            elapsed = max(0.0, time.perf_counter() - self._worker_started_at)
            base = self._worker_status_text or self._t("status_processing", default="処理中...")
            self.var_status.set(f"{base} ({self._t('elapsed_label', default='経過')} {elapsed:.1f}s)")
        self.after(50, self._poll_queue)

    def _run_in_worker(self, fn, *args, **kwargs):
        if self._worker_running:
            return

        def progress_cb(done: int, total: int, message: str):
            self._ui_queue.put(("progress", done, total, message))

        kwargs["progress_cb"] = progress_cb

        def worker():
            try:
                fn(*args, **kwargs)
            except Exception as e:
                self._ui_queue.put(("error", e))
            finally:
                self._ui_queue.put(("done",))

        self._set_busy(True, self._t("status_starting", default="開始！"))
        th = threading.Thread(target=worker, daemon=True)
        th.start()

