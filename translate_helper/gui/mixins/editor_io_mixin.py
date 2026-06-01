
import shutil
from collections import defaultdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from lxml import etree as LET

from ...core.xml import find_language, iter_entries_with_id, load_tree, write_tree
from ...operations import insert_missing_target_entries

class EditorIOMixin:
    """Editor file I/O: load targets, save/save-as/discard, inline edit, insert missing."""

    def _clear_editor_unsaved_state(self) -> None:
        self._cancel_editor_auto_apply_job()
        self._cancel_editor_inline_edit()
        self._editor_dirty_values = {}
        self._editor_undo_stack = []
        self._editor_redo_stack = []

    def _confirm_editor_unsaved_changes(
        self,
        *,
        for_close: bool = False,
        discard_on_continue: bool = False,
    ) -> bool:
        self.run_editor_apply_current()
        if not self._editor_dirty_values:
            return True

        prompt_key = "editor_unsaved_changes_close_confirm" if for_close else "editor_unsaved_changes_load_confirm"
        answer = messagebox.askyesnocancel(
            self._t("editor_unsaved_changes_title", default="Unsaved Changes"),
            self._t(
                prompt_key,
                default=(
                    "There are unsaved edits.\n"
                    "Yes: save and continue\n"
                    "No: continue without saving\n"
                    "Cancel: stop"
                ),
            ),
        )
        if answer is None:
            return False
        if answer:
            self.run_editor_save_targets()
            return not self._editor_dirty_values
        if discard_on_continue:
            self._clear_editor_unsaved_state()
        return True

    def _group_editor_changes_by_xml(self) -> dict[str, dict[str, str]]:
        changed_by_xml: dict[str, dict[str, str]] = {}
        for key, val in self._editor_dirty_values.items():
            xml_path = key.split("::", 1)[0]
            changed_by_xml.setdefault(xml_path, {})[key] = val
        return changed_by_xml

    def _apply_editor_changes_and_write(
        self,
        *,
        target_lang: str,
        changed_by_xml: dict[str, dict[str, str]],
        mode: str,
        save_as_single_file: Path | None = None,
        save_as_dir: Path | None = None,
    ) -> tuple[int, list[str], list[str]]:
        updated = 0
        outputs: list[str] = []
        errors: list[str] = []

        for xml_path, changed in changed_by_xml.items():
            p = Path(xml_path).resolve()
            if not p.exists():
                errors.append(f"{p.name}: file not found")
                continue

            try:
                tree = load_tree(str(p))
                lang_el = find_language(tree.getroot(), target_lang)
            except Exception as e:
                errors.append(f"{p.name}: {e}")
                continue

            # Safety check: id + occurrence order must match load-time snapshot.
            seen: dict[str, int] = {}
            current_keys: list[str] = []
            for entry in iter_entries_with_id(lang_el):
                sid = str(entry.get("id") or "").strip()
                if not sid:
                    continue
                seen[sid] = seen.get(sid, 0) + 1
                occ = seen[sid]
                current_keys.append(f"{str(p)}::{sid}::{occ}")
            expected_keys = self._editor_key_order_by_xml.get(str(p), [])
            if expected_keys and current_keys != expected_keys:
                errors.append(
                    f"{p.name}: "
                    f"{self._t('editor_id_order_changed_abort', default='ID順が読込時から変化しています（保存中止）')}"
                )
                continue

            seen.clear()
            for entry in iter_entries_with_id(lang_el):
                sid = str(entry.get("id") or "").strip()
                if not sid:
                    continue
                seen[sid] = seen.get(sid, 0) + 1
                occ = seen[sid]
                row_key = f"{str(p)}::{sid}::{occ}"
                if row_key not in changed:
                    continue
                entry.text = LET.CDATA(changed[row_key])
                updated += 1

            if mode == "inplace":
                bak = Path(str(p) + ".bak")
                try:
                    shutil.copy2(p, bak)
                except Exception:
                    pass
                dest = p
            elif mode == "save_as_single":
                if save_as_single_file is None:
                    errors.append(f"{p.name}: save_as path missing")
                    continue
                dest = save_as_single_file.resolve()
            elif mode == "save_as_dir":
                if save_as_dir is None:
                    errors.append(f"{p.name}: save_as dir missing")
                    continue
                dest = (save_as_dir.resolve() / p.name).resolve()
            else:
                errors.append(f"{p.name}: invalid save mode")
                continue

            write_tree(tree, str(dest))
            outputs.append(str(dest))

        return updated, outputs, errors

    def run_editor_load_targets(self, confirm_unsaved: bool = True):
        if confirm_unsaved and not self._confirm_editor_unsaved_changes(discard_on_continue=True):
            return
        self.run_editor_apply_current()
        target_lang = self.var_target_lang.get().strip()
        source_lang = self.var_source_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_please_set", default="target_lang を指定してね！"))
            return
        if not source_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("source_lang_please_set", default="source_lang を指定してね！"))
            return

        translated_mod = self.var_translated_mod_dir.get().strip()
        source_mod = self.var_source_mod_dir.get().strip()
        if self._te_use_all_xml() and translated_mod and source_mod:
            need_reload = not self._te_target_xml_all
            try:
                cur_t = str(Path(translated_mod).resolve())
                cur_s = str(Path(source_mod).resolve())
            except Exception:
                cur_t = translated_mod
                cur_s = source_mod
            if cur_t != self._te_loaded_translated_mod or cur_s != self._te_loaded_source_mod:
                need_reload = True
            if need_reload:
                self._load_translate_editor_folders()
                translated_mod = self.var_translated_mod_dir.get().strip()
                source_mod = self.var_source_mod_dir.get().strip()

        pairs = self._get_active_te_xml_pairs()

        pair_paths: list[tuple[str, Path, Path | None]] = []
        missing_source_files: list[str] = []
        if translated_mod and pairs:
            for label, src_name, tgt_name in pairs:
                tgt = (Path(translated_mod) / "localization" / tgt_name).resolve()
                src = (Path(source_mod) / "localization" / src_name).resolve() if source_mod else None
                tgt_exists = tgt.exists()
                src_exists = bool(src and src.exists())
                if not tgt_exists and not src_exists:
                    continue
                if source_mod and not src_exists:
                    missing_source_files.append(f"{src_name} (target={tgt_name})")
                pair_paths.append((label, tgt, src if src_exists else None))
        else:
            tgt_file = self.var_target_file.get().strip()
            src_file = self.var_source_file.get().strip()
            if tgt_file and Path(tgt_file).exists():
                src_p = Path(src_file).resolve() if src_file and Path(src_file).exists() else None
                if src_file and not src_p:
                    missing_source_files.append(Path(src_file).name)
                pair_paths.append((Path(tgt_file).name, Path(tgt_file).resolve(), src_p))

        if not pair_paths:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("edit_target_xml_not_found", default="編集対象XMLが見つかりませんでした。"))
            return

        rows: list[dict[str, object]] = []
        current_dirty = dict(self._editor_dirty_values)
        new_original: dict[str, str] = {}
        order_by_xml: dict[str, list[str]] = {}
        tgt_src_info: dict[str, tuple[str | None, str]] = {}
        source_maps_by_xml: dict[str, dict[str, list[str]]] = {}
        source_lang_by_xml: dict[str, str] = {}
        global_source_texts_by_sid: dict[str, list[str]] = {}
        global_source_occurrences_by_sid: dict[str, list[tuple[str, str, int, str]]] = {}
        source_loaded_files = 0
        source_warnings: list[str] = []
        self._load_skip_mod()
        for _, tgt_path, src_path in pair_paths:
            p_key = str(tgt_path.resolve())
            src_map: dict[str, list[str]] = {}
            _cur_src_lang = source_lang
            if src_path:
                try:
                    src_tree = load_tree(str(src_path))
                    src_root = src_tree.getroot()
                    available_langs: list[str] = []
                    for lang_el in src_root.xpath(".//language[@id]"):
                        lid = str(lang_el.get("id") or "").strip()
                        if lid and lid not in available_langs:
                            available_langs.append(lid)

                    src_lang_el = None
                    used_lang = ""
                    for cand in self._language_candidates(source_lang, available_langs):
                        try:
                            src_lang_el = find_language(src_root, cand)
                            used_lang = cand
                            _cur_src_lang = cand
                            break
                        except Exception:
                            continue
                    if src_lang_el is None:
                        warn = self._t(
                            "source_lang_not_found_available",
                            default="source_lang='{source_lang}' が見つかりません (available={available})",
                        ).format(
                            source_lang=source_lang,
                            available=",".join(available_langs) or "-",
                        )
                        source_warnings.append(
                            f"{src_path.name}: {warn}"
                        )
                    elif used_lang != source_lang:
                        source_warnings.append(
                            f"{src_path.name}: source_lang fallback {source_lang} -> {used_lang}"
                        )
                    if src_lang_el is not None:
                        source_loaded_files += 1

                    if src_lang_el is not None:
                        src_seen: dict[str, int] = {}
                        for entry in iter_entries_with_id(src_lang_el):
                            sid = str(entry.get("id") or "").strip()
                            if not sid:
                                continue
                            text = entry.text or ""
                            src_map.setdefault(sid, []).append(text)
                            src_seen[sid] = src_seen.get(sid, 0) + 1
                            global_source_texts_by_sid.setdefault(sid, []).append(text)
                            global_source_occurrences_by_sid.setdefault(sid, []).append(
                                (p_key, tgt_path.name, src_seen[sid], text)
                            )
                except Exception as e:
                    source_warnings.append(
                        f"{src_path.name}: "
                        f"{self._t('source_load_failed_with_error', default='source読込失敗 ({error})').format(error=e)}"
                    )
                    src_map = {}

            source_maps_by_xml[p_key] = src_map
            source_lang_by_xml[p_key] = _cur_src_lang

        global_target_seen: dict[str, int] = {}
        for _, tgt_path, src_path in pair_paths:
            tgt_lang_el = None
            tgt_exists = tgt_path.exists()
            if tgt_exists:
                try:
                    tgt_tree = load_tree(str(tgt_path))
                    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)
                except Exception:
                    continue

            p_key = str(tgt_path.resolve())
            src_map = source_maps_by_xml.get(p_key, {})
            _cur_src_lang = source_lang_by_xml.get(p_key, source_lang)
            tgt_src_info[p_key] = (str(src_path) if src_path else None, _cur_src_lang)
            seen: dict[str, int] = {}
            file_keys: list[str] = []
            if tgt_lang_el is not None:
                for entry in iter_entries_with_id(tgt_lang_el):
                    sid = str(entry.get("id") or "").strip()
                    if not sid:
                        continue
                    seen[sid] = seen.get(sid, 0) + 1
                    occ = seen[sid]
                    original = entry.text or ""
                    key = f"{p_key}::{sid}::{occ}"
                    file_keys.append(key)
                    cur = current_dirty.get(key, original)
                    new_original[key] = original
                    if cur == original and key in current_dirty:
                        current_dirty.pop(key, None)

                    global_target_seen[sid] = global_target_seen.get(sid, 0) + 1
                    global_occ = global_target_seen[sid]
                    src_list = src_map.get(sid, [])
                    if occ - 1 < len(src_list):
                        source_text = src_list[occ - 1]
                    else:
                        global_src_list = global_source_texts_by_sid.get(sid, [])
                        source_text = global_src_list[global_occ - 1] if global_occ - 1 < len(global_src_list) else ""
                    status = self._derive_editor_status(source_text, cur)
                    if status == "untranslated" and self._is_skip_marked(p_key, sid, source_text):
                        status = "skipped"
                    rows.append(
                        {
                            "key": key,
                            "xml_path": p_key,
                            "file_name": tgt_path.name,
                            "sid": sid,
                            "occurrence": occ,
                            "source_text": source_text,
                            "status": status,
                            "text": cur,
                        }
                    )
            order_by_xml[p_key] = file_keys

        for src_sid, src_occurrences in global_source_occurrences_by_sid.items():
            tgt_count = global_target_seen.get(src_sid, 0)
            for global_idx, (p_key, file_name, occ, src_text) in enumerate(src_occurrences, start=1):
                if global_idx <= tgt_count:
                    continue
                missing_key = f"missing::{p_key}::{src_sid}::{occ}"
                rows.append(
                    {
                        "key": missing_key,
                        "xml_path": p_key,
                        "file_name": file_name,
                        "sid": src_sid,
                        "occurrence": occ,
                        "source_text": src_text,
                        "status": "missing_target",
                        "text": "",
                    }
                )

        self._editor_rows_all = rows
        self._editor_original_values = new_original
        self._editor_key_order_by_xml = order_by_xml
        self._editor_tgt_to_src_info = tgt_src_info
        self._editor_dirty_values = {
            k: v for k, v in current_dirty.items() if k in new_original and v != new_original[k]
        }
        self._editor_undo_stack = []
        self._editor_redo_stack = []
        self._refresh_editor_preview()
        missing_source_rows = sum(1 for r in rows if str(r.get("status", "")) == "missing_source")
        missing_target_rows = sum(1 for r in rows if str(r.get("status", "")) == "missing_target")
        self._log(
            f"[editor] load targets: files={len(pair_paths)}, rows={len(rows)}, "
            f"source_lang={source_lang}, target_lang={target_lang}\n"
        )
        self._log(
            f"[editor] source rows missing: {missing_source_rows}/{len(rows)}  "
            f"target rows missing: {missing_target_rows}/{len(rows)} "
            f"(source_loaded_files={source_loaded_files})\n"
        )
        if missing_source_files:
            show = ", ".join(missing_source_files[:8])
            more = f" ... +{len(missing_source_files) - 8}" if len(missing_source_files) > 8 else ""
            self._log(f"[editor] source xml not found: {show}{more}\n")
        if source_warnings:
            for msg in source_warnings[:20]:
                self._log(f"[editor] warn: {msg}\n")
            if len(source_warnings) > 20:
                self._log(f"[editor] warn: ...and {len(source_warnings) - 20} more\n")
        if rows and missing_source_rows == len(rows):
            messagebox.showwarning(
                self._t("ui_msg_225", default="警告"),
                self._t(
                    "all_rows_missing_source_warning",
                    default="すべての行が missing_source です。\nsource_mod/source_lang の組み合わせを確認してください（ログにも詳細を出力）。",
                ),
            )

    def _start_editor_inline_edit(self, iid: str, col: str) -> None:
        if col != "#3":
            return
        bbox = self.tv_editor.bbox(iid, col)
        if not bbox:
            return
        x, y, w, h = bbox
        values = self.tv_editor.item(iid, "values")
        if not values:
            return
        text_disp = str(values[2])
        self._cancel_editor_inline_edit()
        self._editor_edit_iid = iid
        self._editor_edit_col = col
        self.ent_editor_inline = ttk.Entry(self.tv_editor)
        self.ent_editor_inline.insert(0, text_disp)
        self.ent_editor_inline.place(x=x, y=y, width=w, height=h)
        self.ent_editor_inline.focus_set()
        self.ent_editor_inline.select_range(0, "end")
        self.ent_editor_inline.bind("<Return>", lambda _e: self._commit_editor_inline_edit())
        self.ent_editor_inline.bind("<Escape>", lambda _e: self._cancel_editor_inline_edit())
        self.ent_editor_inline.bind("<FocusOut>", lambda _e: self._commit_editor_inline_edit())

    def _cancel_editor_inline_edit(self) -> None:
        if hasattr(self, "ent_editor_inline") and self.ent_editor_inline:
            try:
                self.ent_editor_inline.destroy()
            except Exception:
                pass
        self.ent_editor_inline = None
        self._editor_edit_iid = ""
        self._editor_edit_col = ""

    def _commit_editor_inline_edit(self) -> None:
        if not getattr(self, "ent_editor_inline", None):
            return
        iid = self._editor_edit_iid
        new_disp = self.ent_editor_inline.get()
        self._cancel_editor_inline_edit()
        if not iid:
            return
        key = self._editor_iid_to_key.get(iid, "")
        if not key:
            return
        new_text = new_disp.replace("\\n", "\n")
        self._apply_editor_value(
            key,
            new_text,
            record_history=True,
            clear_redo=True,
        )
        self._refresh_editor_preview()

    def _on_editor_double_click(self, event) -> None:
        iid = self.tv_editor.identify_row(event.y)
        if not iid:
            return
        self.tv_editor.selection_set(iid)
        self.tv_editor.focus(iid)
        self._sync_editor_text_from_selected()
        if hasattr(self, "txt_editor_body"):
            self.txt_editor_body.focus_set()

    def run_editor_save_targets(self):
        self.run_editor_apply_current()
        if not self._editor_dirty_values:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("save_target", default="保存対象の変更がありません。"))
            return

        target_lang = self.var_target_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_please_set", default="target_lang を指定してね！"))
            return

        changed_by_xml = self._group_editor_changes_by_xml()
        updated, outputs, errors = self._apply_editor_changes_and_write(
            target_lang=target_lang,
            changed_by_xml=changed_by_xml,
            mode="inplace",
        )

        saved_xmls = {str(Path(p).resolve()) for p in outputs}
        for k, v in list(self._editor_dirty_values.items()):
            xml_path = k.split("::", 1)[0]
            if xml_path not in saved_xmls:
                continue
            self._editor_original_values[k] = v
            self._editor_dirty_values.pop(k, None)

        # Keep history only for unsaved edits.
        if not self._editor_dirty_values:
            self._editor_undo_stack = []
            self._editor_redo_stack = []

        self._refresh_editor_preview()
        self._log(f"[editor] saved updates={updated}\n")
        for out in outputs[:20]:
            self._log(f"[editor] output={out}\n")
        if len(outputs) > 20:
            self._log(f"[editor] ...and {len(outputs) - 20} more files\n")
        if errors:
            for msg in errors[:20]:
                self._log(f"[editor] error={msg}\n")
            if len(errors) > 20:
                self._log(f"[editor] ...and {len(errors) - 20} more errors\n")
            messagebox.showwarning(self._t("ui_msg_225", default="警告"), f"一部保存できませんでした。\n件数: {len(errors)}")

    def run_editor_save_as_targets(self):
        self.run_editor_apply_current()
        if not self._editor_dirty_values:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("save_target", default="保存対象の変更がありません。"))
            return

        target_lang = self.var_target_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_please_set", default="target_lang を指定してね！"))
            return

        changed_by_xml = self._group_editor_changes_by_xml()
        xml_count = len(changed_by_xml)
        if xml_count <= 0:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("save_target", default="保存対象の変更がありません。"))
            return

        single_file: Path | None = None
        out_dir: Path | None = None
        if xml_count == 1:
            only_xml = next(iter(changed_by_xml.keys()))
            default_name = Path(only_xml).name
            p = filedialog.asksaveasfilename(
                title=self._t("save_dest_xml", default="別名保存先（XML）"),
                defaultextension=".xml",
                initialfile=default_name,
                filetypes=[("XML", "*.xml"), ("All", "*.*")],
            )
            if not p:
                return
            single_file = Path(p)
            mode = "save_as_single"
        else:
            p = filedialog.askdirectory(title=self._t("save_dest_dir_xml", default="別名保存先フォルダ（複数XML）"))
            if not p:
                return
            out_dir = Path(p)
            mode = "save_as_dir"

        updated, outputs, errors = self._apply_editor_changes_and_write(
            target_lang=target_lang,
            changed_by_xml=changed_by_xml,
            mode=mode,
            save_as_single_file=single_file,
            save_as_dir=out_dir,
        )

        self._log(f"[editor] save-as updates={updated}\n")
        for out in outputs[:20]:
            self._log(f"[editor] save-as output={out}\n")
        if len(outputs) > 20:
            self._log(f"[editor] ...and {len(outputs) - 20} more files\n")
        if errors:
            for msg in errors[:20]:
                self._log(f"[editor] save-as error={msg}\n")
            if len(errors) > 20:
                self._log(f"[editor] ...and {len(errors) - 20} more errors\n")
            messagebox.showwarning(self._t("ui_msg_225", default="警告"), f"一部保存できませんでした。\n件数: {len(errors)}")

    def run_editor_discard_changes(self):
        if not self._editor_dirty_values and not self._editor_undo_stack and not self._editor_redo_stack:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("discard", default="破棄する変更がありません。"))
            return

        if not self._confirm_editor_unsaved_changes(discard_on_continue=True):
            return

        self.run_editor_load_targets(confirm_unsaved=False)

    def run_editor_insert_missing_target(self, keys: "list[str | None]" = None):
        """Insert missing_target entries into their respective XML files.

        Parameters
        ----------
        keys:
            List of ``missing::`` row keys to insert.  ``None`` means insert
            all ``missing_target`` rows currently loaded in the editor.
        """
        target_lang = self.var_target_lang.get().strip()
        if not target_lang:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_lang_please_set", default="target_lang を指定してね！"))
            return

        # Gather the rows to insert
        if keys is None:
            missing_rows = [r for r in self._editor_rows_all if str(r.get("key", "")).startswith("missing::")]
        else:
            key_set = set(keys)
            missing_rows = [r for r in self._editor_rows_all if str(r.get("key", "")) in key_set]

        if not missing_rows:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("target_missing_target_row", default="挿入対象の missing_target 行がありません。"))
            return

        # Group by target XML
        by_xml: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for row in missing_rows:
            # key format: missing::{p_key}::{sid}::{occ}
            k = str(row.get("key", ""))
            parts = k.split("::", 3)
            if len(parts) != 4:
                continue
            _, p_key, sid, occ_s = parts
            try:
                occ = int(occ_s)
            except ValueError:
                continue
            by_xml[p_key].append((sid, occ))

        if not by_xml:
            messagebox.showerror(self._t("error_msg", default="エラー"), self._t("target_failed", default="挿入対象の解析に失敗しました。"))
            return

        total_entries = sum(len(v) for v in by_xml.values())
        ok = messagebox.askyesno(
            self._t("confirm_msg", default="確認"),
            self._t(
                "insert_missing_target_confirm_msg",
                default="{file_count} ファイル / {entry_count} エントリをターゲットXMLに追加します。\n（元ファイルは .bak にバックアップされます）\n続けますか？",
            ).format(file_count=len(by_xml), entry_count=total_entries),
        )
        if not ok:
            return

        total_inserted = 0
        all_warnings: list[str] = []
        errors: list[str] = []

        for p_key, entries in by_xml.items():
            src_info = self._editor_tgt_to_src_info.get(p_key)
            if not src_info or not src_info[0]:
                errors.append(
                    f"{self._t('source_xml_unknown', default='ソースXMLが不明:')} {Path(p_key).name}"
                )
                continue
            src_path, src_lang = src_info
            try:
                n, warns = insert_missing_target_entries(
                    target_file=p_key,
                    source_file=src_path,
                    target_lang=target_lang,
                    source_lang=src_lang,
                    entries_to_insert=set(entries),
                )
                total_inserted += n
                all_warnings.extend(warns)
            except Exception as e:
                errors.append(f"{Path(p_key).name}: {e}")

        self._log(f"[editor] insert_missing: inserted={total_inserted}, files={len(by_xml)}\n")
        for w in all_warnings:
            self._log(f"[editor] insert_missing warn: {w}\n")
        for e in errors:
            self._log(f"[editor] insert_missing error: {e}\n")

        if errors:
            messagebox.showwarning(
                self._t("ui_msg_225", default="警告"),
                self._t(
                    "partial_error_with_more_count",
                    default="一部エラー: {first_error}{more}",
                ).format(
                    first_error=errors[0],
                    more=(
                        self._t("other_error_count_suffix", default=" 他{count}件").format(count=len(errors) - 1)
                        if len(errors) > 1
                        else ""
                    ),
                ),
            )

        # Reload to reflect inserted entries
        self._clear_editor_unsaved_state()
        self.run_editor_load_targets(confirm_unsaved=False)

    def run_editor_insert_selected_missing_target(self):
        """Insert the currently selected missing_target row only."""
        sel = self.tv_editor.selection()
        if not sel:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("row_select", default="行を選択してください。"))
            return
        keys = [self._editor_iid_to_key.get(iid, "") for iid in sel]
        keys = [k for k in keys if k.startswith("missing::")]
        if not keys:
            messagebox.showinfo(self._t("info_msg", default="情報"), self._t("selected_row_missing_target", default="選択行に missing_target がありません。"))
            return
        self.run_editor_insert_missing_target(keys=keys)
