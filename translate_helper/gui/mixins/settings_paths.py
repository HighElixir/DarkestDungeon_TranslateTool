
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import tkinter as tk

from ...core import load_settings, read_env_value, save_settings, write_env_value
from ...core.app_paths import (
    cache_dir_path,
    default_app_home,
    generic_rules_file_path,
    persist_app_home,
    settings_file_path,
)
from ...translate_editor.mt import GAS_DEFAULT_URL
from ..path_history import PathHistoryManager
from ..validators import localize_validation_error, validate_common_inputs

class SettingsPathMixin:
    """Settings, path history, and common input helper methods for the GUI."""

    @staticmethod
    def _storage_root_existing_entries(root: Path) -> list[str]:
        items: list[str] = []
        for subdir in ("settings", "cache"):
            base = (root / subdir).resolve()
            if not base.exists() or not base.is_dir():
                continue
            for child in sorted(base.iterdir(), key=lambda p: (not p.is_file(), p.name.lower())):
                items.append(f"{subdir}/{child.name}")
        return items

    @staticmethod
    def _clamp_percent(value: object, default: float) -> float:
        try:
            v = float(value)
        except Exception:
            v = float(default)
        if v < 0:
            return 0.0
        if v > 100:
            return 100.0
        return v

    @staticmethod
    def _clamp_positive_int(value: object, default: int) -> int:
        try:
            v = int(float(value))
        except Exception:
            v = int(default)
        if v < 1:
            return 1
        return v

    def _load_settings(self):
        data = load_settings()
        self._settings = data if isinstance(data, dict) else {}
        self.var_storage_root.set(str(default_app_home()))
        dd_root = str(self._settings.get("dd_root", "")).strip()
        if dd_root:
            self.var_dd_root.set(dd_root)

        mt_provider = str(self._settings.get("mt_provider", "")).strip().lower()
        if mt_provider:
            self.var_mt_provider.set(mt_provider)
        if mt_provider == "gas":
            gas_url = str(self._settings.get("mt_gas_url", "")).strip()
            if gas_url:
                self.var_mt_base_url.set(gas_url)
        ui_lang = str(self._settings.get("ui_lang", "ja")).strip().lower() or "ja"
        self.var_ui_lang.set(ui_lang)

        fuzzy_default = float(getattr(self, "_EDITOR_FUZZY_THRESHOLD", 72.0))
        fuzzy_value = self._clamp_percent(
            self._settings.get("editor_fuzzy_threshold", fuzzy_default),
            fuzzy_default,
        )
        self.var_editor_fuzzy_threshold.set(f"{fuzzy_value:g}")
        timeout_default = int(getattr(self, "_AUTOCP_TIMEOUT_DEFAULT_SEC", 180))
        timeout_value = self._clamp_positive_int(
            self._settings.get("autocp_timeout_sec", timeout_default),
            timeout_default,
        )
        self.var_autocp_timeout_sec.set(str(timeout_value))
        self.var_autocp_keep_injected_colours.set(
            bool(self._settings.get("autocp_keep_injected_colours", True))
        )
        self.var_loc2_prefix.set(str(self._settings.get("autocp_loc2_prefix", "")).strip())
        generic_rules_file = str(self._settings.get("generic_rules_file", "")).strip()
        if not generic_rules_file:
            generic_rules_file = str(generic_rules_file_path())
        self.var_generic_rules_file.set(generic_rules_file)
        te_mode = str(self._settings.get("te_xml_mode", "all")).strip().lower()
        if te_mode not in ("all", "individual"):
            te_mode = "all"
        self.var_te_xml_mode.set(te_mode)
        self.var_te_auto_all_xml.set(te_mode == "all")

        self._path_history = PathHistoryManager.from_settings_value(
            self._settings.get("recent_paths", {})
        )
        raw_snippets = self._settings.get("snippets", [])
        self._editor_snippets: list[dict[str, str]] = [
            s for s in raw_snippets
            if isinstance(s, dict) and isinstance(s.get("label"), str) and isinstance(s.get("text"), str)
        ]

    def _save_settings(self):
        self._settings["dd_root"] = self.var_dd_root.get().strip()
        provider = self.var_mt_provider.get().strip().lower() or "mock"
        self._settings["mt_provider"] = provider
        self._settings["ui_lang"] = self.var_ui_lang.get().strip().lower() or "ja"
        if provider == "gas":
            gas_url = self.var_mt_base_url.get().strip() or GAS_DEFAULT_URL
            self._settings["mt_gas_url"] = gas_url
        fuzzy_default = float(getattr(self, "_EDITOR_FUZZY_THRESHOLD", 72.0))
        fuzzy_value = self._clamp_percent(self.var_editor_fuzzy_threshold.get(), fuzzy_default)
        self.var_editor_fuzzy_threshold.set(f"{fuzzy_value:g}")
        self._settings["editor_fuzzy_threshold"] = fuzzy_value
        timeout_default = int(getattr(self, "_AUTOCP_TIMEOUT_DEFAULT_SEC", 180))
        timeout_value = self._clamp_positive_int(self.var_autocp_timeout_sec.get(), timeout_default)
        self.var_autocp_timeout_sec.set(str(timeout_value))
        self._settings["autocp_timeout_sec"] = timeout_value
        self._settings["autocp_keep_injected_colours"] = bool(
            self.var_autocp_keep_injected_colours.get()
        )
        self._settings["autocp_loc2_prefix"] = self.var_loc2_prefix.get().strip()
        self._settings["generic_rules_file"] = self.var_generic_rules_file.get().strip()
        te_mode = self.var_te_xml_mode.get().strip().lower()
        if te_mode not in ("all", "individual"):
            te_mode = "all"
        self.var_te_xml_mode.set(te_mode)
        self.var_te_auto_all_xml.set(te_mode == "all")
        self._settings["te_xml_mode"] = te_mode
        self._settings["recent_paths"] = self._path_history.as_settings_value()
        self._settings["snippets"] = getattr(self, "_editor_snippets", [])
        save_settings(self._settings)

    def _sync_mt_provider_inputs(self) -> None:
        provider = self.var_mt_provider.get().strip().lower()
        if provider == "gas":
            gas_url = str(self._settings.get("mt_gas_url", "")).strip() or GAS_DEFAULT_URL
            self.var_mt_base_url.set(gas_url)

        env_key = self._MT_ENV_KEYS.get(provider, "")
        self.var_mt_api_key.set(read_env_value(env_key, "") if env_key else "")

    def _persist_mt_credentials(self, provider: str, api_key: str, base_url: str) -> None:
        env_key = self._MT_ENV_KEYS.get(provider, "")
        if env_key:
            write_env_value(env_key, api_key)
        if provider == "gas":
            self._settings["mt_gas_url"] = base_url.strip() or GAS_DEFAULT_URL
        self._settings["mt_provider"] = provider
        self._save_settings()

    def _on_mt_provider_selected(self, _event=None) -> None:
        self._sync_mt_provider_inputs()
        self._save_settings()

    def _save_mt_options(self) -> None:
        provider = self.var_mt_provider.get().strip().lower() or "mock"
        api_key = self.var_mt_api_key.get().strip()
        base_url = self.var_mt_base_url.get().strip()
        self._persist_mt_credentials(provider=provider, api_key=api_key, base_url=base_url)
        self._log(f"[options] mt settings saved: provider={provider}\n")

    def _save_ui_language_options(self) -> None:
        lang = self.var_ui_lang.get().strip().lower() or "ja"
        self.var_ui_lang.set(lang)
        self._save_settings()
        self._log(f"[options] ui language saved: {lang}\n")
        messagebox.showinfo(
            self._t("info_msg", default="情報"),
            self._t(
                "ui_language_saved_it_will_be_applied_after_restart",
                default="UI言語を保存しました。再起動後に反映されます。",
            ),
        )

    def _save_search_options(self) -> None:
        fuzzy_default = float(getattr(self, "_EDITOR_FUZZY_THRESHOLD", 72.0))
        fuzzy_value = self._clamp_percent(self.var_editor_fuzzy_threshold.get(), fuzzy_default)
        self.var_editor_fuzzy_threshold.set(f"{fuzzy_value:g}")
        self._save_settings()
        if hasattr(self, "_refresh_editor_preview"):
            self._refresh_editor_preview()
        self._log(f"[options] search settings saved: editor_fuzzy_threshold={fuzzy_value:g}\n")

    def _save_autocp_options(self) -> None:
        timeout_default = int(getattr(self, "_AUTOCP_TIMEOUT_DEFAULT_SEC", 180))
        timeout_value = self._clamp_positive_int(self.var_autocp_timeout_sec.get(), timeout_default)
        self.var_autocp_timeout_sec.set(str(timeout_value))
        keep_colours = bool(self.var_autocp_keep_injected_colours.get())
        self._save_settings()
        self._log(
            f"[options] autocp settings saved: timeout={timeout_value}s, "
            f"keep_injected_colours={int(keep_colours)}\n"
        )

    def _browse_storage_root_dir(self) -> None:
        p = filedialog.askdirectory(
            title=self._t("settings_cache_save_dest_dir_select", default="設定/キャッシュ保存先フォルダを選択"),
            initialdir=self.var_storage_root.get().strip() or str(default_app_home()),
        )
        if p:
            self.var_storage_root.set(str(Path(p).expanduser().resolve()))

    @staticmethod
    def _storage_root_existing_entries_preview(existing_entries: list[str], limit: int = 8) -> str:
        preview = "\n".join(f"- {name}" for name in existing_entries[:limit])
        if len(existing_entries) > limit:
            preview += f"\n... +{len(existing_entries) - limit}"
        return preview

    def _ask_storage_root_existing_data_action(
        self,
        new_home: Path,
        existing_entries: list[str],
    ) -> str | None:
        result: dict[str, str | None] = {"choice": None}
        dlg = tk.Toplevel(self)
        dlg.title(self._t("confirm_msg", default="確認"))
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)
        dlg.protocol("WM_DELETE_WINDOW", dlg.destroy)

        pad = 10
        frm = ttk.Frame(dlg)
        frm.pack(fill="both", expand=True, padx=12, pady=12)

        ttk.Label(
            frm,
            text=self._t(
                "storage_root_existing_data_prompt",
                default=(
                    "The selected destination already contains settings/cache data.\n"
                    "Choose whether to use the existing data or overwrite it with the current data."
                ),
            ),
            justify="left",
        ).pack(anchor="w")

        ttk.Label(
            frm,
            text=f"{self._t('save_dest', default='保存先')}: {new_home}",
            justify="left",
            wraplength=560,
        ).pack(anchor="w", pady=(6, 0))

        preview_box = ttk.LabelFrame(
            frm,
            text=self._t("existing_data_preview", default="Existing data preview"),
        )
        preview_box.pack(fill="both", expand=True, pady=(8, 0))
        ttk.Label(
            preview_box,
            text=self._storage_root_existing_entries_preview(existing_entries),
            justify="left",
            wraplength=560,
        ).pack(anchor="w", padx=pad, pady=pad)

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(10, 0))

        def _close(choice: str | None) -> None:
            result["choice"] = choice
            dlg.destroy()

        ttk.Button(
            btns,
            text=self._t("cancel_button", default="キャンセル"),
            command=lambda: _close(None),
        ).pack(side="right")
        ttk.Button(
            btns,
            text=self._t("storage_root_overwrite_button", default="上書きする"),
            command=lambda: _close("overwrite"),
        ).pack(side="right", padx=(0, 6))
        ttk.Button(
            btns,
            text=self._t("storage_root_use_existing_button", default="Use Existing Data"),
            command=lambda: _close("use_existing"),
        ).pack(side="right", padx=(0, 6))

        dlg.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() // 2) - (dlg.winfo_width() // 2)
        py = self.winfo_rooty() + (self.winfo_height() // 2) - (dlg.winfo_height() // 2)
        dlg.geometry(f"+{max(px, 0)}+{max(py, 0)}")
        dlg.focus_force()
        self.wait_window(dlg)
        return result["choice"]

    def _reload_storage_root_state(self) -> None:
        self._load_settings()
        self._sync_mt_provider_inputs()
        if hasattr(self, "_load_mod_pair_cache_from_storage"):
            self._load_mod_pair_cache_from_storage()
        if hasattr(self, "_load_rules_cache_from_storage"):
            self._load_rules_cache_from_storage()
        if hasattr(self, "_refresh_mod_pair_cache_widget"):
            self._refresh_mod_pair_cache_widget()
        self._refresh_history_widgets()
        if hasattr(self, "_sync_rules_file_for_translated_mod"):
            self._sync_rules_file_for_translated_mod()
        if hasattr(self, "_refresh_term_hits"):
            self._refresh_term_hits()
        if hasattr(self, "_refresh_view_menu_mod_actions"):
            self._refresh_view_menu_mod_actions()
        if hasattr(self, "_refresh_te_xml_mode_widgets"):
            self._refresh_te_xml_mode_widgets()
        if hasattr(self, "_refresh_editor_preview"):
            self._refresh_editor_preview()

    def _save_storage_root_options(self) -> None:
        raw = self.var_storage_root.get().strip()
        if not raw:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("save_dest_dir_please_set", default="保存先フォルダを指定してね！"))
            return
        new_home = Path(raw).expanduser().resolve()
        current_home = default_app_home().resolve()
        existing_entries = self._storage_root_existing_entries(new_home)
        action = "overwrite"
        if new_home != current_home and existing_entries:
            action = self._ask_storage_root_existing_data_action(
                new_home,
                existing_entries,
            )
            if action is None:
                return

        new_home = persist_app_home(new_home)
        self.var_storage_root.set(str(new_home))
        # Ensure target layout exists.
        _ = settings_file_path().parent
        _ = cache_dir_path()
        if action == "use_existing":
            self._reload_storage_root_state()
            self._log(
                f"[options] storage root switched to existing data: {new_home} "
                f"(settings={settings_file_path().parent}, cache={cache_dir_path()})\n"
            )
            messagebox.showinfo(
                self._t("save_complete_msg", default="保存完了"),
                self._t(
                    "storage_root_using_existing_msg",
                    default="Updated the save destination and switched to the existing data there.\nsettings: {settings_dir}\ncache: {cache_dir}",
                ).format(
                    settings_dir=settings_file_path().parent,
                    cache_dir=cache_dir_path(),
                ),
            )
            return
        # Persist in-memory state to the newly selected home immediately.
        self._save_settings()
        self._persist_mt_credentials(
            provider=self.var_mt_provider.get().strip().lower() or "mock",
            api_key=self.var_mt_api_key.get().strip(),
            base_url=self.var_mt_base_url.get().strip(),
        )
        if hasattr(self, "_save_mod_pair_cache_to_storage"):
            self._save_mod_pair_cache_to_storage()
        if hasattr(self, "_save_rules_cache_to_storage"):
            self._save_rules_cache_to_storage()
        self._log(
            f"[options] storage root saved: {new_home} "
            f"(settings={settings_file_path().parent}, cache={cache_dir_path()})\n"
        )
        messagebox.showinfo(
            self._t("save_complete_msg", default="保存完了"),
            self._t(
                "storage_root_updated_msg",
                default="保存先を更新しました。\nsettings: {settings_dir}\ncache: {cache_dir}",
            ).format(
                settings_dir=settings_file_path().parent,
                cache_dir=cache_dir_path(),
            ),
        )

    def _record_recent_path(self, key: str, value: str, save: bool = True) -> None:
        if not self._path_history.record(key, value):
            return
        if save:
            self._save_settings()
        self._refresh_history_widgets()

    def _set_path_with_history(
        self,
        key: str,
        var: tk.StringVar,
        value: str,
        save: bool = True,
    ) -> None:
        if not self._path_history.set_var_and_record(key, var, value):
            return
        if save:
            self._save_settings()
        self._refresh_history_widgets()
        if key == "translated_mod":
            self._sync_rules_file_for_translated_mod()
            self._refresh_term_hits()
        elif key == "rules_file":
            try:
                if getattr(self, "_rules_scope_current", "mod") == "generic":
                    self.var_generic_rules_file.set(var.get().strip())
            except Exception:
                pass
            self._refresh_term_hits()

    def _refresh_history_widgets(self) -> None:
        mappings: list[tuple[str, ttk.Combobox]] = []
        for key, attr in [
            ("dd_root", "cmb_hist_dd_root"),
            ("translated_mod", "cmb_hist_translated_mod"),
            ("source_mod", "cmb_hist_source_mod"),
            ("rules_file", "cmb_hist_rules_file"),
            ("rules_file", "cmb_hist_rules_apply_file"),
            ("memory_translated_mod", "cmb_hist_mem_translated_mod"),
            ("memory_source_mod", "cmb_hist_mem_source_mod"),
        ]:
            if hasattr(self, attr):
                mappings.append((key, getattr(self, attr)))
        self._path_history.refresh_comboboxes(mappings)

    def _browse_target(self):
        p = filedialog.askopenfilename(
            title=self._t("target_file_select", default="target_file を選択"), filetypes=[("XML", "*.xml"), ("All", "*.*")]
        )
        if p:
            self.var_target_file.set(p)

    def _browse_source(self):
        p = filedialog.askopenfilename(
            title=self._t("source_file_select", default="source_file を選択"), filetypes=[("XML", "*.xml"), ("All", "*.*")]
        )
        if p:
            self.var_source_file.set(p)

    def _browse_out(self):
        p = filedialog.asksaveasfilename(
            title=self._t("out_file_select", default="out_file を選択"),
            defaultextension=".xml",
            filetypes=[("XML", "*.xml"), ("All", "*.*")],
        )
        if p:
            self.var_out_file.set(p)

    def _browse_out_keys(self):
        p = filedialog.asksaveasfilename(
            title=self._t("common_keys_save_dest", default="common keys 保存先"),
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("All", "*.*")],
        )
        if p:
            self.var_out_keys.set(p)

    def _browse_report(self):
        p = filedialog.asksaveasfilename(
            title=self._t("fill_save_dest", default="fill レポート保存先"),
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("All", "*.*")],
        )
        if p:
            self.var_report_file.set(p)

    def _browse_dd_root(self):
        p = filedialog.askdirectory(title=self._t("dd_dir_darkestdungeon", default="DDルートフォルダ（DarkestDungeon）"))
        if p:
            self._set_path_with_history("dd_root", self.var_dd_root, p)

    def _browse_translated_mod_dir(self):
        p = filedialog.askdirectory(title=self._t("translated_mod_dir_select", default="翻訳modフォルダを選択"))
        if p:
            self._set_path_with_history("translated_mod", self.var_translated_mod_dir, p)

    def _browse_source_mod_dir(self):
        p = filedialog.askdirectory(title=self._t("source_mod_dir_select", default="元modフォルダを選択"))
        if p:
            self._set_path_with_history("source_mod", self.var_source_mod_dir, p)

    def _browse_rules_file(self):
        p = filedialog.askopenfilename(
            title=self._t("term_json_select", default="用語JSONを選択"),
            filetypes=[("JSON", "*.json"), ("All", "*.*")],
        )
        if p:
            self._set_path_with_history("rules_file", self.var_rules_file, p)

    def _browse_mem_translated_mod_dir(self):
        p = filedialog.askdirectory(title=self._t("translated_mod_dir_select", default="翻訳modフォルダを選択"))
        if p:
            self._set_path_with_history("memory_translated_mod", self.var_mem_translated_mod_dir, p)

    def _browse_mem_source_mod_dir(self):
        p = filedialog.askdirectory(title=self._t("source_mod_dir_select_2", default="原語modフォルダを選択"))
        if p:
            self._set_path_with_history("memory_source_mod", self.var_mem_source_mod_dir, p)

    def _browse_mem_out_file(self):
        ext = ".tsv" if self.var_mem_format.get() == "tsv" else ".tmx"
        p = filedialog.asksaveasfilename(
            title=self._t("output_file_select", default="出力ファイルを選択"),
            defaultextension=ext,
            filetypes=[("TSV/TMX", "*.tsv *.tmx"), ("All", "*.*")],
        )
        if p:
            self.var_mem_out_file.set(p)

    def _refresh_out_state(self):
        st = "normal" if self.var_out_mode.get() == "out" else "disabled"
        self.ent_out.configure(state=st)
        self.btn_out.configure(state=st)

    def _refresh_report_state(self):
        st = "normal" if self.var_make_report.get() else "disabled"
        self.ent_report.configure(state=st)
        self.btn_report.configure(state=st)

    def _validate_common(self) -> tuple[str, str, str, str | None]:
        try:
            return validate_common_inputs(
                target_file=self.var_target_file.get(),
                target_lang=self.var_target_lang.get(),
                source_file=self.var_source_file.get(),
                source_lang=self.var_source_lang.get(),
            )
        except ValueError as e:
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                localize_validation_error(e, self._t),
            )
            return None

    def _validate_target_only(self) -> tuple[str, str | None]:
        target_file = self.var_target_file.get().strip()
        target_lang = self.var_target_lang.get().strip()
        if not target_file or not Path(target_file).exists():
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                self._t("target_file", default="target_file が未指定か、存在しないよ！"),
            )
            return None
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_is_empty_alert", default="target_lang が空だよ！"))
            return None
        return target_file, target_lang

    def _get_out_file(self) -> str | None:
        if self.var_out_mode.get() == "out":
            p = self.var_out_file.get().strip()
            if not p:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("out_file_please_set", default="out_file を指定してね！"))
                return None
            return p
        return None

