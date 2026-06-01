
from pathlib import Path
from tkinter import messagebox

from ...operations import do_comment, do_common, do_fill_source_order_with_report, do_update
from ...translate_editor import (
    MTProviderConfig,
    apply_machine_translation_to_target,
    build_mt_provider,
    apply_rules_to_target_xml,
    build_compare_rows,
    collect_memory_rows_from_mod_pair,
    preview_rules_on_target_xml,
    recover_missing_cdata_in_target_xml,
    run_translate_editor_autocp,
    test_mt_provider_translation,
    write_memory_tmx,
    write_memory_tsv,
)
from ..validators import (
    localize_validation_error,
    validate_autocp_inputs,
    validate_localization_xml_dir,
)

class RunOpsMixin:
    """Run-command handlers for the GUI."""

    def _collect_editor_mt_plan(
        self,
        *,
        limit: int | None = None,
    ) -> list[tuple[str, str, str, int]]:
        rows: list[tuple[str, str, str, int]] = []
        for row in self._editor_rows_all:
            key = str(row.get("key", ""))
            if not key or key.startswith("missing::"):
                continue
            source_text = str(row.get("source_text", ""))
            if not source_text.strip():
                continue
            sid = str(row.get("sid", ""))
            occ = int(row.get("occurrence", 0))
            rows.append((key, source_text, sid, occ))
            if limit and len(rows) >= limit:
                break
        return rows

    def _apply_editor_mt_batch(self, results: list[tuple[str, str]], provider: str) -> None:
        if not results:
            return
        self._push_editor_undo_group_start()
        applied = 0
        last_key = ""
        for key, translated in results:
            if self._apply_editor_value(
                key,
                translated,
                record_history=True,
                clear_redo=False,
            ):
                applied += 1
                last_key = key
        self._close_editor_undo_group(applied)
        self._refresh_editor_preview()
        if last_key:
            self._editor_selected_key = last_key
            try:
                self._focus_editor_row_by_key(last_key)
            except Exception:
                pass
        self._log(f"[mt] editor_applied={applied} ({provider})\n")

    def _all_xml_compare_rows_from_editor(self, limit: int = 2000) -> list[dict]:
        rows: list[dict] = []
        for row in self._editor_rows_all[:limit]:
            rows.append(
                {
                    "file_name": str(row.get("file_name", "")),
                    "sid": str(row.get("sid", "")),
                    "occurrence": int(row.get("occurrence", 0)),
                    "source_text": str(row.get("source_text", "")),
                    "target_text": str(row.get("text", "")),
                    "status": str(row.get("status", "")),
                }
            )
        return rows

    def run_autocp(self, confirm: bool = True):
        if not self._ensure_translate_editor_context():
            return
        if confirm:
            ok = messagebox.askyesno(
                self._t("confirm_msg", default="確認"),
                self._t(
                    "translate_editor_loc2_source_mod_path_workshop_resources_colours",
                    default="translateEditor から loc2 を再生成する？\n元modパスに workshop を含む場合は resources/colours を使って処理するよ。",
                ),
            )
            if not ok:
                return

        dd_root = self.var_dd_root.get().strip()
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()
        target_xml = self.var_target_file.get().strip()
        source_xml = self.var_source_file.get().strip()
        target_lang = self.var_target_lang.get().strip() or "japanese"
        loc2_prefix = self._sanitize_loc2_prefix(self.var_loc2_prefix.get())
        self.var_loc2_prefix.set(loc2_prefix)
        timeout_sec = self._autocp_timeout_sec_value()
        if timeout_sec is None:
            return
        try:
            dd_root, translated_mod, source_mod = validate_autocp_inputs(
                dd_root=dd_root,
                translated_mod_dir=translated_mod,
                source_mod_dir=source_mod,
                target_xml_path=target_xml,
                source_xml_path=source_xml,
            )
        except ValueError as e:
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                localize_validation_error(e, self._t),
            )
            return
        keep_injected_colours = bool(self.var_autocp_keep_injected_colours.get())
        self._upsert_current_mod_pair_cache()
        self._save_settings()

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[translateEditor/autocp] start\n"))
            self._ui_queue.put(("log", f"[translateEditor/autocp] timeout={timeout_sec}s\n"))
            self._ui_queue.put(
                (
                    "log",
                    f"[translateEditor/autocp] keep_injected_colours={int(keep_injected_colours)}\n",
                )
            )
            self._ui_queue.put(
                (
                    "log",
                    f"[translateEditor/autocp] loc2_name={self._loc2_output_name_from_prefix(loc2_prefix, target_lang)}\n",
                )
            )
            result = run_translate_editor_autocp(
                dd_root=dd_root,
                translated_mod_dir=translated_mod,
                source_mod_dir=source_mod,
                target_xml_path=target_xml,
                source_xml_path=source_xml,
                loc2_prefix=loc2_prefix,
                target_lang=target_lang,
                exe_timeout_sec=timeout_sec,
                keep_injected_colours=keep_injected_colours,
                progress_cb=progress_cb,
            )
            self._ui_queue.put(
                ("log", f"[translateEditor/autocp] steam_mode={result.get('steam_mode', '0')}\n")
            )
            self._ui_queue.put(
                ("log", f"[translateEditor/autocp] output={result['output_loc2']}\n")
            )
            if result.get("elapsed_sec"):
                self._ui_queue.put(
                    ("log", f"[translateEditor/autocp] elapsed={result.get('elapsed_sec')}s\n")
                )
            if result.get("exe_elapsed_sec"):
                self._ui_queue.put(
                    ("log", f"[translateEditor/autocp] exe_elapsed={result.get('exe_elapsed_sec')}s\n")
                )
            if result.get("tmp_dir"):
                self._ui_queue.put(
                    ("log", f"[translateEditor/autocp] tmp_cleaned={result.get('tmp_dir')}\n")
                )
            self._ui_queue.put(("log", "[translateEditor/autocp] done\n\n"))

        self._run_in_worker(task)

    def run_translate_compare(self):
        if self._te_use_all_xml() and not self._te_xml_all:
            self._load_translate_editor_folders()
        selected_xmls = self._get_selected_te_xml_names()
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()
        target_lang = self.var_target_lang.get().strip()
        source_lang = self.var_source_lang.get().strip()

        use_multi = bool(selected_xmls and translated_mod and source_mod)
        editor_rows_for_compare: list[dict | None] = None
        target_file = ""
        source_file = ""
        if not use_multi:
            if not self._ensure_translate_editor_context():
                return
            v = self._validate_common()
            if not v:
                return
            target_file, target_lang, source_file, source_lang = v
        else:
            if not target_lang or not source_lang:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_source_lang_please_set", default="target_lang / source_lang を指定してね！"))
                return
            if self._te_use_all_xml():
                self.run_editor_apply_current()
                try:
                    cur_t = str(Path(translated_mod).resolve())
                    cur_s = str(Path(source_mod).resolve())
                except Exception:
                    cur_t = translated_mod
                    cur_s = source_mod
                need_reload = (
                    not self._editor_rows_all
                    or cur_t != self._te_loaded_translated_mod
                    or cur_s != self._te_loaded_source_mod
                )
                if need_reload:
                    self.run_editor_load_targets(confirm_unsaved=False)
                editor_rows_for_compare = self._all_xml_compare_rows_from_editor(limit=2000)

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[compare] start\n"))
            rows: list[dict] = []
            if editor_rows_for_compare is not None:
                rows = list(editor_rows_for_compare)
                if progress_cb:
                    progress_cb(len(rows), len(rows), "compare: using all-XML editor rows")
            elif use_multi:
                total_files = len(selected_xmls)
                for idx, xml_name in enumerate(selected_xmls, start=1):
                    src = Path(source_mod) / "localization" / xml_name
                    tgt = Path(translated_mod) / "localization" / xml_name
                    if not src.exists() or not tgt.exists():
                        continue
                    if progress_cb:
                        progress_cb(idx, total_files, f"compare: {xml_name} ({idx}/{total_files})")
                    remain = 2000 - len(rows)
                    if remain <= 0:
                        break
                    part = build_compare_rows(
                        source_file=str(src),
                        source_lang=source_lang,
                        target_file=str(tgt),
                        target_lang=target_lang,
                        limit=remain,
                    )
                    for r in part:
                        rows.append(
                            {
                                "file_name": xml_name,
                                "sid": r.sid,
                                "occurrence": r.occurrence,
                                "source_text": r.source_text,
                                "target_text": r.target_text,
                                "status": r.status,
                            }
                        )
                    if len(rows) >= 2000:
                        break
            else:
                if progress_cb:
                    progress_cb(0, 0, "compare: loading xml...")
                part = build_compare_rows(
                    source_file=source_file,
                    source_lang=source_lang,
                    target_file=target_file,
                    target_lang=target_lang,
                    limit=2000,
                )
                for r in part:
                    rows.append(
                        {
                            "file_name": Path(target_file).name,
                            "sid": r.sid,
                            "occurrence": r.occurrence,
                            "source_text": r.source_text,
                            "target_text": r.target_text,
                            "status": r.status,
                        }
                    )
            by_status: dict[str, int] = {}
            for r in rows:
                st = str(r.get("status", ""))
                by_status[st] = by_status.get(st, 0) + 1
            self._ui_queue.put(("log", f"[compare] rows={len(rows)}\n"))
            for k, n in sorted(by_status.items()):
                self._ui_queue.put(("log", f"[compare] {k}={n}\n"))
            self._ui_queue.put(("log", "[compare] done\n\n"))
            self.after(0, lambda: self._set_compare_rows(rows))

        self._run_in_worker(task)

    def _set_compare_rows(self, rows: list[object]) -> None:
        self._compare_rows_all = list(rows)
        self._refresh_compare_preview()

    def run_fill_missing_target_from_compare(self):
        if self._te_use_all_xml() and not self._te_xml_all:
            self._load_translate_editor_folders()
        selected_xmls = self._get_selected_te_xml_names()
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()
        target_lang = self.var_target_lang.get().strip()
        source_lang = self.var_source_lang.get().strip()

        use_multi = bool(selected_xmls and translated_mod and source_mod)
        target_file = ""
        source_file = ""
        if not use_multi:
            if not self._ensure_translate_editor_context():
                return
            v = self._validate_common()
            if not v:
                return
            target_file, target_lang, source_file, source_lang = v
        else:
            if not target_lang or not source_lang:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_source_lang_please_set", default="target_lang / source_lang を指定してね！"))
                return

        ok = messagebox.askyesno(
            self._t("confirm_msg", default="確認"),
            self._t(
                "compare_fill_missing_confirm_msg",
                default="missing_target の不足分を target XML に追記する？\nこの操作は target_file を直接更新します。",
            ),
        )
        if not ok:
            return

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[compare-fill-missing] start\n"))
            added_total = 0
            added_by_id: dict[str, int] = {}
            if use_multi:
                total_files = len(selected_xmls)
                for idx, xml_name in enumerate(selected_xmls, start=1):
                    src = Path(source_mod) / "localization" / xml_name
                    tgt = Path(translated_mod) / "localization" / xml_name
                    if not src.exists() or not tgt.exists():
                        continue
                    if progress_cb:
                        progress_cb(idx, total_files, f"fill-missing: {xml_name} ({idx}/{total_files})")
                    added, by_id = do_fill_source_order_with_report(
                        source_file=str(src),
                        source_lang=source_lang,
                        target_file=str(tgt),
                        target_lang=target_lang,
                        out_file=None,
                        report_file=None,
                        progress_cb=None,
                    )
                    added_total += added
                    for sid, n in by_id.items():
                        added_by_id[sid] = added_by_id.get(sid, 0) + n
            else:
                added_total, added_by_id = do_fill_source_order_with_report(
                    source_file=source_file,
                    source_lang=source_lang,
                    target_file=target_file,
                    target_lang=target_lang,
                    out_file=None,
                    report_file=None,
                    progress_cb=progress_cb,
                )
            self._ui_queue.put(("log", f"[compare-fill-missing] added_total={added_total}\n"))
            if added_by_id:
                top = sorted(added_by_id.items(), key=lambda x: (-x[1], x[0]))[:20]
                for sid, n in top:
                    self._ui_queue.put(("log", f"  {sid}: +{n}\n"))
                if len(added_by_id) > 20:
                    self._ui_queue.put(
                        ("log", f"  ...and {len(added_by_id) - 20} more ids\n")
                    )
            rows: list[dict] = []
            if use_multi:
                for xml_name in selected_xmls:
                    src = Path(source_mod) / "localization" / xml_name
                    tgt = Path(translated_mod) / "localization" / xml_name
                    if not src.exists() or not tgt.exists():
                        continue
                    remain = 2000 - len(rows)
                    if remain <= 0:
                        break
                    part = build_compare_rows(
                        source_file=str(src),
                        source_lang=source_lang,
                        target_file=str(tgt),
                        target_lang=target_lang,
                        limit=remain,
                    )
                    for r in part:
                        rows.append(
                            {
                                "file_name": xml_name,
                                "sid": r.sid,
                                "occurrence": r.occurrence,
                                "source_text": r.source_text,
                                "target_text": r.target_text,
                                "status": r.status,
                            }
                        )
            else:
                part = build_compare_rows(
                    source_file=source_file,
                    source_lang=source_lang,
                    target_file=target_file,
                    target_lang=target_lang,
                    limit=2000,
                )
                for r in part:
                    rows.append(
                        {
                            "file_name": Path(target_file).name,
                            "sid": r.sid,
                            "occurrence": r.occurrence,
                            "source_text": r.source_text,
                            "target_text": r.target_text,
                            "status": r.status,
                        }
                    )
            self._ui_queue.put(("log", "[compare-fill-missing] done\n\n"))
            self.after(0, lambda: self._set_compare_rows(rows))

        self._run_in_worker(task)

    def run_rule_preview(self):
        target_lang = self.var_target_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_is_empty_alert", default="target_lang が空だよ！"))
            return

        rules = self._load_rule_definitions()
        if not rules:
            return

        translated_mod = self.var_translated_mod_dir.get().strip()
        if self._te_use_all_xml() and translated_mod and not self._te_target_xml_all:
            self._load_translate_editor_folders()

        target_file = self.var_target_file.get().strip()
        use_multi = bool(
            self._te_use_all_xml()
            and translated_mod
            and self._te_target_xml_all
        )
        if not use_multi and (not target_file or not Path(target_file).exists()):
            v = self._validate_target_only()
            if not v:
                return
            target_file, target_lang = v

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[rules-preview] start\n"))
            if use_multi:
                total_changed = 0
                preview_lines = 0
                total_files = len(self._te_target_xml_all)
                for idx, xml_name in enumerate(self._te_target_xml_all, start=1):
                    p = Path(translated_mod) / "localization" / xml_name
                    if not p.exists():
                        continue
                    if progress_cb:
                        progress_cb(idx, total_files, f"rules-preview: {xml_name} ({idx}/{total_files})")
                    rows = preview_rules_on_target_xml(
                        target_file=str(p),
                        target_lang=target_lang,
                        rules=rules,
                        limit=2000,
                    )
                    if not rows:
                        continue
                    total_changed += len(rows)
                    self._ui_queue.put(("log", f"[rules-preview] {xml_name}: changed={len(rows)}\n"))
                    for r in rows:
                        if preview_lines >= 30:
                            break
                        before = r.before.replace("\n", "\\n")[:80]
                        after = r.after.replace("\n", "\\n")[:80]
                        self._ui_queue.put(
                            ("log", f"  {xml_name}:{r.sid}: ({r.changed_count}) {before} -> {after}\n")
                        )
                        preview_lines += 1
                self._ui_queue.put(("log", f"[rules-preview] changed_entries={total_changed}\n"))
            else:
                rows = preview_rules_on_target_xml(
                    target_file=target_file,
                    target_lang=target_lang,
                    rules=rules,
                    limit=200,
                )
                self._ui_queue.put(("log", f"[rules-preview] changed_entries={len(rows)}\n"))
                for r in rows[:30]:
                    before = r.before.replace("\n", "\\n")[:80]
                    after = r.after.replace("\n", "\\n")[:80]
                    self._ui_queue.put(
                        ("log", f"  {r.sid}: ({r.changed_count}) {before} -> {after}\n")
                    )
                if len(rows) > 30:
                    self._ui_queue.put(("log", f"  ...and {len(rows) - 30} more\n"))
            self._ui_queue.put(("log", "[rules-preview] done\n\n"))

        self._run_in_worker(task)

    def run_rule_apply(self):
        target_lang = self.var_target_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_is_empty_alert", default="target_lang が空だよ！"))
            return

        rules = self._load_rule_definitions()
        if not rules:
            return

        translated_mod = self.var_translated_mod_dir.get().strip()
        if self._te_use_all_xml() and translated_mod and not self._te_target_xml_all:
            self._load_translate_editor_folders()

        target_file = self.var_target_file.get().strip()
        use_multi = bool(
            self._te_use_all_xml()
            and translated_mod
            and self._te_target_xml_all
        )
        if not use_multi and (not target_file or not Path(target_file).exists()):
            v = self._validate_target_only()
            if not v:
                return
            target_file, target_lang = v

        out_file = self._get_out_file()
        if use_multi and out_file:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("xml_out_file", default="全XML一括では out_file 指定は使えません（上書きモードを使ってね）"))
            return

        ok = messagebox.askyesno(self._t("confirm_msg", default="確認"), self._t("rule_replace", default="ルール置換を適用する？"))
        if not ok:
            return

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[rules-apply] start\n"))
            if use_multi:
                total_changed = 0
                total_replaced = 0
                total_files = len(self._te_target_xml_all)
                for idx, xml_name in enumerate(self._te_target_xml_all, start=1):
                    p = Path(translated_mod) / "localization" / xml_name
                    if not p.exists():
                        continue
                    if progress_cb:
                        progress_cb(idx, total_files, f"rules-apply: {xml_name} ({idx}/{total_files})")
                    changed_entries, total_replacements, _ = apply_rules_to_target_xml(
                        target_file=str(p),
                        target_lang=target_lang,
                        rules=rules,
                        out_file=None,
                    )
                    total_changed += changed_entries
                    total_replaced += total_replacements
                    if changed_entries > 0:
                        self._ui_queue.put(
                            ("log", f"[rules-apply] {xml_name}: changed={changed_entries}, replaced={total_replacements}\n")
                        )
                self._ui_queue.put(("log", f"[rules-apply] changed_entries={total_changed}\n"))
                self._ui_queue.put(("log", f"[rules-apply] total_replacements={total_replaced}\n"))
                self._ui_queue.put(("log", f"[rules-apply] output=translated_mod/localization/*.xml\n"))
            else:
                changed_entries, total_replacements, dest = apply_rules_to_target_xml(
                    target_file=target_file,
                    target_lang=target_lang,
                    rules=rules,
                    out_file=out_file,
                )
                self._ui_queue.put(("log", f"[rules-apply] changed_entries={changed_entries}\n"))
                self._ui_queue.put(("log", f"[rules-apply] total_replacements={total_replacements}\n"))
                self._ui_queue.put(("log", f"[rules-apply] output={dest}\n"))
            self._ui_queue.put(("log", "[rules-apply] done\n\n"))

        self._run_in_worker(task)

    def run_recover_cdata(self):
        target_lang = self.var_target_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_is_empty_alert", default="target_lang が空だよ！"))
            return

        translated_mod = self.var_translated_mod_dir.get().strip()
        if self._te_use_all_xml() and translated_mod and not self._te_target_xml_all:
            self._load_translate_editor_folders()

        target_file = self.var_target_file.get().strip()
        use_multi = bool(
            self._te_use_all_xml()
            and translated_mod
            and self._te_target_xml_all
        )
        if not use_multi and (not target_file or not Path(target_file).exists()):
            v = self._validate_target_only()
            if not v:
                return
            target_file, target_lang = v

        out_file = self._get_out_file()
        if use_multi and out_file:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("xml_out_file", default="全XML一括では out_file 指定は使えません（上書きモードを使ってね）"))
            return

        ok = messagebox.askyesno(
            self._t("confirm_msg", default="確認"),
            self._t(
                "recover_cdata_confirm_msg",
                default="未CDATAの訳文だけを一括でCDATA化する？\n（既にCDATAの行は変更しません）",
            ),
        )
        if not ok:
            return

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[cdata-recover] start\n"))
            if use_multi:
                total_wrapped = 0
                total_scanned = 0
                total_files = len(self._te_target_xml_all)
                for idx, xml_name in enumerate(self._te_target_xml_all, start=1):
                    p = Path(translated_mod) / "localization" / xml_name
                    if not p.exists():
                        continue
                    if progress_cb:
                        progress_cb(idx, total_files, f"cdata-recover: {xml_name} ({idx}/{total_files})")
                    wrapped, scanned, _ = recover_missing_cdata_in_target_xml(
                        target_file=str(p),
                        target_lang=target_lang,
                        out_file=None,
                        include_empty=False,
                    )
                    total_wrapped += wrapped
                    total_scanned += scanned
                    if wrapped > 0:
                        self._ui_queue.put(
                            ("log", f"[cdata-recover] {xml_name}: wrapped={wrapped}, scanned={scanned}\n")
                        )
                self._ui_queue.put(("log", f"[cdata-recover] wrapped={total_wrapped}\n"))
                self._ui_queue.put(("log", f"[cdata-recover] scanned={total_scanned}\n"))
                self._ui_queue.put(("log", "[cdata-recover] output=translated_mod/localization/*.xml\n"))
            else:
                wrapped, scanned, dest = recover_missing_cdata_in_target_xml(
                    target_file=target_file,
                    target_lang=target_lang,
                    out_file=out_file,
                    include_empty=False,
                )
                self._ui_queue.put(("log", f"[cdata-recover] wrapped={wrapped}\n"))
                self._ui_queue.put(("log", f"[cdata-recover] scanned={scanned}\n"))
                self._ui_queue.put(("log", f"[cdata-recover] output={dest}\n"))
            self._ui_queue.put(("log", "[cdata-recover] done\n\n"))

        self._run_in_worker(task)

    def run_machine_translate(self):
        if self._te_use_all_xml() and not self._te_xml_all:
            self._load_translate_editor_folders()

        selected_xmls = self._get_selected_te_xml_names()
        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()

        target_file = ""
        source_file = ""
        target_lang = self.var_target_lang.get().strip()
        source_lang = self.var_source_lang.get().strip()

        use_multi = bool(selected_xmls and translated_mod and source_mod)
        if not use_multi:
            if not self._ensure_translate_editor_context():
                return
            v = self._validate_common()
            if not v:
                return
            target_file, target_lang, source_file, source_lang = v
        else:
            if not target_lang or not source_lang:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_source_lang_please_set", default="target_lang / source_lang を指定してね！"))
                return

        out_file = self._get_out_file()
        if use_multi and out_file:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("xml_out_file", default="全XML一括では out_file 指定は使えません（上書きモードを使ってね）"))
            return

        provider = self.var_mt_provider.get().strip().lower()
        api_key = self.var_mt_api_key.get().strip()
        model = self.var_mt_model.get().strip()
        base_url = self.var_mt_base_url.get().strip()
        limit_text = self.var_mt_limit.get().strip()
        self.var_mt_overwrite_non_empty.set(True)
        overwrite_non_empty = True

        if provider in ("openai", "deepl") and not api_key:
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                self._t(
                    "provider_api_key_please_set",
                    default="{provider} の API key を指定してね！",
                ).format(provider=provider),
            )
            return

        limit: int | None = None
        if limit_text:
            try:
                limit = int(limit_text)
            except ValueError:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("limit_please_set", default="limit は整数で指定してね！"))
                return
            if limit <= 0:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("limit_1_please_set", default="limit は1以上を指定してね！"))
                return

        ok = messagebox.askyesno(
            self._t("confirm_msg", default="確認"),
            self._t(
                "machine_translate_confirm_msg",
                default="機械翻訳を適用する？\nsource_file の原語テキストを target_file へ反映するよ。",
            ),
        )
        if not ok:
            return

        self._persist_mt_credentials(provider=provider, api_key=api_key, base_url=base_url)

        cfg = MTProviderConfig(
            provider=provider,
            api_key=api_key,
            model=model,
            base_url=base_url,
        )

        use_editor_mt = False
        if self._sync_translate_editor_selected_xml():
            self.run_editor_apply_current()
            if not self._editor_rows_all:
                self.run_editor_load_targets(confirm_unsaved=False)
            use_editor_mt = bool(self._editor_rows_all)

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[mt] start\n"))
            translated = 0
            failed = 0
            dest = ""
            first_error: str | None = None

            def on_mt_error(_idx: int, _total: int, _source_text: str, err: Exception) -> None:
                nonlocal first_error
                if first_error:
                    return
                first_error = str(err).replace("\r", " ").replace("\n", " ").strip()
            if use_editor_mt:
                provider_impl = build_mt_provider(cfg)
                plan = self._collect_editor_mt_plan(limit=limit)
                total = len(plan)
                results: list[tuple[str, str]] = []
                for idx, (key, source_text, _sid, _occ) in enumerate(plan, start=1):
                    if progress_cb and (idx == 1 or idx % 20 == 0 or idx == total):
                        progress_cb(idx, total, f"mt: translating... ({idx}/{total})")
                    try:
                        translated_text = provider_impl.translate_batch(
                            [source_text],
                            source_lang=source_lang,
                            target_lang=target_lang,
                        )[0]
                    except Exception as e:
                        failed += 1
                        on_mt_error(idx, total, source_text, e)
                        continue
                    results.append((key, str(translated_text)))
                translated = len(results)
                dest = self._t("translate_editor_tab", default="translateEditor")
                self._ui_queue.put(("editor_apply_batch_mt", results, provider))
            elif use_multi:
                remaining = limit
                total_files = len(selected_xmls)
                for idx, xml_name in enumerate(selected_xmls, start=1):
                    src = Path(source_mod) / "localization" / xml_name
                    tgt = Path(translated_mod) / "localization" / xml_name
                    if not src.exists() or not tgt.exists():
                        continue
                    if progress_cb:
                        progress_cb(idx, total_files, f"mt: {xml_name} ({idx}/{total_files})")
                    file_limit = remaining if remaining is not None else None
                    tr, fl, _ = apply_machine_translation_to_target(
                        source_file=str(src),
                        source_lang=source_lang,
                        target_file=str(tgt),
                        target_lang=target_lang,
                        provider_config=cfg,
                        out_file=None,
                        overwrite_non_empty=overwrite_non_empty,
                        limit=file_limit,
                        progress_cb=None,
                        error_cb=on_mt_error,
                    )
                    translated += tr
                    failed += fl
                    processed = tr + fl
                    if remaining is not None:
                        remaining -= processed
                        if remaining <= 0:
                            break
                dest = str((Path(translated_mod) / "localization").resolve())
            else:
                translated, failed, dest = apply_machine_translation_to_target(
                    source_file=source_file,
                    source_lang=source_lang,
                    target_file=target_file,
                    target_lang=target_lang,
                    provider_config=cfg,
                    out_file=out_file,
                    overwrite_non_empty=overwrite_non_empty,
                    limit=limit,
                    progress_cb=progress_cb,
                    error_cb=on_mt_error,
                )
            self._ui_queue.put(("log", f"[mt] provider={provider}\n"))
            self._ui_queue.put(("log", f"[mt] translated={translated}\n"))
            self._ui_queue.put(("log", f"[mt] failed={failed}\n"))
            if failed > 0 and first_error:
                self._ui_queue.put(("log", f"[mt] first_error={first_error}\n"))
            self._ui_queue.put(("log", f"[mt] output={Path(dest).resolve()}\n"))
            self._ui_queue.put(("log", "[mt] done\n\n"))

        self._run_in_worker(task)

    def run_mt_provider_test(self):
        provider = self.var_mt_provider.get().strip().lower() or "mock"
        api_key = self.var_mt_api_key.get().strip()
        model = self.var_mt_model.get().strip()
        base_url = self.var_mt_base_url.get().strip()
        if provider in ("openai", "deepl") and not api_key:
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                self._t(
                    "provider_api_key_please_set",
                    default="{provider} の API key を指定してね！",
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

        def task(progress_cb=None):
            _ = progress_cb
            self._ui_queue.put(("log", f"\n[mt-test] {provider} start\n"))
            translated = test_mt_provider_translation(
                provider_config=cfg,
                text=self._t("hello", default="Hello"),
                source_lang="en",
                target_lang="ja",
            )
            self._ui_queue.put(("log", f"[mt-test] {provider} ok: Hello -> {translated}\n"))
            self._ui_queue.put(("log", f"[mt-test] {provider} done\n\n"))

        self._run_in_worker(task)

    def run_gas_mt_test(self):
        self.run_mt_provider_test()

    def run_export_memory(self):
        translated_mod_dir = self.var_mem_translated_mod_dir.get().strip()
        source_mod_dir = self.var_mem_source_mod_dir.get().strip()
        if not translated_mod_dir:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("translated_mod_dir_please_set", default="翻訳modフォルダを指定してね！"))
            return
        if not source_mod_dir:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("source_mod_dir_please_set", default="原語modフォルダを指定してね！"))
            return
        try:
            _, _ = validate_localization_xml_dir(
                translated_mod_dir,
                self._t("translated_mod_dir", default="翻訳modフォルダ"),
            )
            _, _ = validate_localization_xml_dir(
                source_mod_dir,
                self._t("source_mod_dir_2", default="原語modフォルダ"),
            )
        except ValueError as e:
            messagebox.showerror(
                self._t("error_msg", default="エラー"),
                localize_validation_error(e, self._t),
            )
            return

        scope = self.var_mem_scope.get().strip()
        format_name = self.var_mem_format.get().strip().lower()
        out_file = self.var_mem_out_file.get().strip()
        if not out_file:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("output_file_please_set", default="出力ファイルを指定してね！"))
            return

        selected_xml = self.var_mem_xml_name.get().strip()
        xml_names = None
        if scope == "selected":
            if not selected_xml:
                messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_xml_select", default="対象XMLを選択してね！"))
                return
            xml_names = [selected_xml]

        src_lang = self.var_mem_source_lang.get().strip() or "en"
        self._record_recent_path("memory_translated_mod", translated_mod_dir)
        self._record_recent_path("memory_source_mod", source_mod_dir)

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[memory-export] start\n"))
            rows = collect_memory_rows_from_mod_pair(
                source_mod_dir=source_mod_dir,
                translated_mod_dir=translated_mod_dir,
                xml_names=xml_names,
            )
            if not rows:
                raise ValueError(self._t("memory_export_no_rows", default="出力対象の行がありませんでした"))

            if format_name == "tsv":
                dest = write_memory_tsv(rows, out_file)
            elif format_name == "tmx":
                dest = write_memory_tmx(rows, out_file, source_lang=src_lang)
            else:
                raise ValueError(self._t("memory_export_format_only_tsv_tmx", default="format は tsv/tmx のみ対応です"))

            self._ui_queue.put(("log", f"[memory-export] format={format_name}\n"))
            self._ui_queue.put(("log", f"[memory-export] rows={len(rows)}\n"))
            self._ui_queue.put(("log", f"[memory-export] output={dest}\n"))
            self._ui_queue.put(("log", "[memory-export] done\n\n"))

        self._run_in_worker(task)

    def run_fill(self):
        v = self._validate_common()
        if not v:
            return
        target_file, target_lang, source_file, source_lang = v
        out_file = self._get_out_file()
        report_file = self.var_report_file.get().strip() if self.var_make_report.get() else None
        if self.var_make_report.get() and not report_file:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("save_dest_is_empty_alert", default="レポート保存先が空だよ！"))
            return

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[fill] start\n"))
            added_total, added_by_id = do_fill_source_order_with_report(
                source_file,
                source_lang,
                target_file,
                target_lang,
                out_file=out_file,
                report_file=report_file,
                progress_cb=progress_cb,
            )
            dest = out_file if out_file else target_file
            self._ui_queue.put(("log", f"[fill] added_total={added_total}\n"))
            self._ui_queue.put(("log", f"[fill] output={Path(dest).resolve()}\n"))
            if report_file:
                self._ui_queue.put(("log", f"[fill] report={Path(report_file).resolve()}\n"))
            if added_by_id:
                top = sorted(added_by_id.items(), key=lambda x: (-x[1], x[0]))[:30]
                self._ui_queue.put(("log", "[fill] added_by_id top:\n"))
                for sid, n in top:
                    self._ui_queue.put(("log", f"  {sid}: +{n}\n"))
                if len(added_by_id) > 30:
                    self._ui_queue.put(
                        ("log", f"  ...and {len(added_by_id) - 30} more ids\n")
                    )
            self._ui_queue.put(("log", "[fill] done\n\n"))

        self._run_in_worker(task)

    def run_common(self):
        v = self._validate_common()
        if not v:
            return
        target_file, target_lang, source_file, source_lang = v

        save = messagebox.askyesno(self._t("confirm_msg", default="確認"), self._t("common_keys_save_no", default="共通キーをテキストに保存する？（Noならログだけ）"))
        out_keys = self.var_out_keys.get().strip() if save else None
        if save and not out_keys:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("save_dest_file_name_is_empty_alert", default="保存先ファイル名が空だよ！"))
            return

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[common] start\n"))
            if progress_cb:
                progress_cb(0, 0, "common: working...")
            n, ids = do_common(
                source_file, source_lang, target_file, target_lang, out_path=out_keys
            )
            self._ui_queue.put(("log", f"[common] count={n}\n"))
            for sid in ids[:300]:
                self._ui_queue.put(("log", f"{sid}\n"))
            if len(ids) > 300:
                self._ui_queue.put(
                    (
                        "log",
                        self._t("log_omitted_count", default="...（省略: {count}件）\n").format(
                            count=len(ids) - 300
                        ),
                    )
                )
            if out_keys:
                self._ui_queue.put(("log", f"[common] saved={Path(out_keys).resolve()}\n"))
            self._ui_queue.put(("log", "[common] done\n\n"))

        self._run_in_worker(task)

    def run_comment(self):
        v = self._validate_common()
        if not v:
            return
        target_file, target_lang, source_file, source_lang = v
        out_file = self._get_out_file()
        mp = self.var_mismatch_policy.get()

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[comment] start\n"))
            inserted, skipped_no_source, skipped_mismatch, skipped_already = do_comment(
                source_file,
                source_lang,
                target_file,
                target_lang,
                mismatch_policy=mp,
                out_file=out_file,
                progress_cb=progress_cb,
            )
            dest = out_file if out_file else target_file
            self._ui_queue.put(("log", f"[comment] inserted={inserted}\n"))
            self._ui_queue.put(
                ("log", f"[comment] skipped_no_source={skipped_no_source}\n")
            )
            self._ui_queue.put(
                ("log", f"[comment] skipped_mismatch({mp})={skipped_mismatch}\n")
            )
            self._ui_queue.put(("log", f"[comment] skipped_already={skipped_already}\n"))
            self._ui_queue.put(("log", f"[comment] output={Path(dest).resolve()}\n"))
            self._ui_queue.put(("log", "[comment] done\n\n"))

        self._run_in_worker(task)

    def run_update(self):
        v = self._validate_common()
        if not v:
            return
        target_file, target_lang, source_file, source_lang = v
        out_file = self._get_out_file()
        mp = self.var_mismatch_policy.get()
        wrap = bool(self.var_wrap_cdata.get())

        ok = messagebox.askyesno(self._t("warning_msg", default="注意"), self._t("update_translation_run", default="updateは翻訳テキストも上書きするよ！ 実行する？"))
        if not ok:
            return

        def task(progress_cb=None):
            self._ui_queue.put(("log", "\n[update] start\n"))
            updated, skipped, mismatched = do_update(
                source_file,
                source_lang,
                target_file,
                target_lang,
                mismatch_policy=mp,
                wrap_cdata=wrap,
                out_file=out_file,
                progress_cb=progress_cb,
            )
            dest = out_file if out_file else target_file
            self._ui_queue.put(("log", f"[update] updated={updated}\n"))
            if mp == "min":
                self._ui_queue.put(("log", f"[update] skipped_due_to_mismatch={skipped}\n"))
            if mismatched:
                self._ui_queue.put(
                    (
                        "log",
                        self._t(
                            "update_mismatched_ids_log",
                            default="[update] mismatched ids（最大50）:\n",
                        ),
                    )
                )
                for sid, sc, tc in mismatched[:50]:
                    self._ui_queue.put(("log", f"  {sid}: {sc} -> {tc}\n"))
            self._ui_queue.put(("log", f"[update] output={Path(dest).resolve()}\n"))
            self._ui_queue.put(("log", "[update] done\n\n"))

        self._run_in_worker(task)
