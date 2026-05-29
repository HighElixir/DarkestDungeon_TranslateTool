from __future__ import annotations

import os
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import List, Optional

from ...core.app_paths import generic_rules_file_path
from ...translate_editor import (
    DEFAULT_GLOSSARY_FILE_NAME,
    RuleDefinition,
    ensure_glossary_json,
    load_rule_definitions_from_json,
    resolve_glossary_json_path,
    upsert_glossary_term,
)


class RulesMixin:
    """Rule editing and glossary helpers for the GUI."""

    def _load_rule_definitions(self) -> Optional[List[RuleDefinition]]:
        path = self.var_rules_file.get().strip()
        if not path:
            self._set_rules_scope(self._rules_scope_current, sync_tabs=False)
            path = self.var_rules_file.get().strip()
            if not path:
                messagebox.showerror(self._t("error_msg", default="Error"), self._t("rules_json_file_please_set", default="Set the rules JSON file first!"))
                return None
        if not Path(path).exists():
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                f"{self._t('rules_json_not_found', default='Rules JSON was not found!')}\n{path}",
            )
            return None
        try:
            rules = self._get_cached_rules_for_path(path)
            if rules is None:
                rules = load_rule_definitions_from_json(path)
                self._cache_rules_for_path(path, rules)
        except Exception as e:
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                f"{self._t('rules_json_load_failed', default='Failed to load rules JSON:')}\n{e}",
            )
            return None
        self._cached_rules = rules
        self._record_recent_path("rules_file", path)
        return rules

    @staticmethod
    def _normalize_rules_scope(scope: str) -> str:
        return "generic" if str(scope or "").strip().lower() == "generic" else "mod"

    def _mod_rules_file_path(self) -> Optional[str]:
        mod_dir = self.var_translated_mod_dir.get().strip()
        if not mod_dir:
            return None
        return resolve_glossary_json_path(mod_dir, DEFAULT_GLOSSARY_FILE_NAME)

    def _set_rules_scope(self, scope: str, *, sync_tabs: bool = True) -> None:
        scope = self._normalize_rules_scope(scope)
        self._rules_scope_current = scope
        if scope == "mod":
            p = self._mod_rules_file_path()
            if p:
                self.var_rules_file.set(p)
                self._record_recent_path("rules_file", p)
        else:
            generic = self.var_generic_rules_file.get().strip()
            if not generic:
                generic = str(generic_rules_file_path())
                self.var_generic_rules_file.set(generic)
            self.var_rules_file.set(generic)
            self._record_recent_path("rules_file", generic)
        if sync_tabs:
            self._sync_rules_scope_tabs()
        self._refresh_term_hits()

    def _sync_rules_scope_tabs(self) -> None:
        idx_edit = 1 if self._normalize_rules_scope(self._rules_scope_edit) == "generic" else 0
        idx_apply = 1 if self._normalize_rules_scope(self._rules_scope_apply) == "generic" else 0
        if hasattr(self, "nb_rule_scope_edit") and self.nb_rule_scope_edit.winfo_exists():
            try:
                self.nb_rule_scope_edit.select(idx_edit)
            except Exception:
                pass
        if hasattr(self, "nb_rule_scope_apply") and self.nb_rule_scope_apply.winfo_exists():
            try:
                self.nb_rule_scope_apply.select(idx_apply)
            except Exception:
                pass

    def _on_rules_scope_tab_changed(self, owner: str, _event=None) -> None:
        owner_norm = "apply" if str(owner).strip().lower() == "apply" else "edit"
        nb = None
        if owner_norm == "apply" and hasattr(self, "nb_rule_scope_apply"):
            nb = self.nb_rule_scope_apply
        elif owner_norm == "edit" and hasattr(self, "nb_rule_scope_edit"):
            nb = self.nb_rule_scope_edit
        if nb is None:
            return
        try:
            idx = int(nb.index("current"))
        except Exception:
            idx = 0
        scope = "generic" if idx == 1 else "mod"
        if owner_norm == "apply":
            self._rules_scope_apply = scope
        else:
            self._rules_scope_edit = scope
        self._set_rules_scope(scope, sync_tabs=False)

    def _sync_rules_file_for_translated_mod(self) -> None:
        mod_dir = self.var_translated_mod_dir.get().strip()
        if not mod_dir or self._normalize_rules_scope(self._rules_scope_current) != "mod":
            return
        p = resolve_glossary_json_path(mod_dir, DEFAULT_GLOSSARY_FILE_NAME)
        self.var_rules_file.set(p)

    def _refresh_term_hits(self) -> None:
        path = self.var_rules_file.get().strip()
        if not path:
            self._term_hits = []
            self.cmb_term_hits.configure(values=[])
            self.var_term_selected.set("")
            self.var_term_status.set(self._t("term_json_not_set_status", default="Term JSON not set"))
            return
        try:
            if not Path(path).exists():
                raise ValueError("rules file not found")
            rules = self._get_cached_rules_for_path(path)
            if rules is None:
                rules = load_rule_definitions_from_json(path)
                self._cache_rules_for_path(path, rules)
            q = self.var_term_search.get().strip().lower()
            terms: List[RuleDefinition] = []
            for r in rules:
                if r.mode != "plain":
                    continue
                if q and q not in r.pattern.lower() and q not in r.replacement.lower():
                    continue
                terms.append(r)
                if len(terms) >= 500:
                    break
        except Exception as e:
            self._term_hits = []
            self.cmb_term_hits.configure(values=[])
            self.var_term_selected.set("")
            self.var_term_status.set(f"{self._t('load_failed_status', default='Load failed:')} {e}")
            return

        self._term_hits = terms
        labels = [f"{t.pattern} => {t.replacement}" + (" [ic]" if t.ignore_case else "") for t in terms]
        self.cmb_term_hits.configure(values=labels)
        if labels and self.var_term_selected.get().strip() not in labels:
            self.var_term_selected.set(labels[0])
            self._on_term_hit_selected()
        if not labels:
            self.var_term_selected.set("")
        self.var_term_status.set(f"hit: {len(labels)}")

    def _on_term_hit_selected(self, _event=None) -> None:
        selected = self.var_term_selected.get().strip()
        if not selected or not self._term_hits:
            return
        labels = [f"{t.pattern} => {t.replacement}" + (" [ic]" if t.ignore_case else "") for t in self._term_hits]
        try:
            idx = labels.index(selected)
        except ValueError:
            return
        term = self._term_hits[idx]
        self.var_term_source.set(term.pattern)
        self.var_term_target.set(term.replacement)
        self.var_term_ignore_case.set(bool(term.ignore_case))

    def run_term_json_init(self):
        if self._normalize_rules_scope(self._rules_scope_current) == "mod":
            mod_dir = self.var_translated_mod_dir.get().strip()
            if not mod_dir:
                messagebox.showerror(self._t("error_msg", default="Error"), self._t("translated_mod_dir_set_first_please_set", default="Set the translation mod folder first!"))
                return
            p = ensure_glossary_json(resolve_glossary_json_path(mod_dir, DEFAULT_GLOSSARY_FILE_NAME))
            self.var_rules_file.set(p)
            self._record_recent_path("rules_file", p)
            self._refresh_term_hits()
            self._log(f"[terms] ready={p}\n")
            return
        p = self._resolve_generic_rules_file_path()
        if not p:
            return
        self._refresh_term_hits()
        self._log(f"[rules-generic] ready={p}\n")

    def run_term_upsert(self):
        mod_dir = self.var_translated_mod_dir.get().strip()
        if not mod_dir:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("translated_mod_dir_set_first_please_set", default="Set the translation mod folder first!"))
            return
        source_text = self.var_term_source.get().strip()
        target_text = self.var_term_target.get().strip()
        if not source_text:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("term_source_text_input", default="Enter a term (source text) first!"))
            return
        p = resolve_glossary_json_path(mod_dir, DEFAULT_GLOSSARY_FILE_NAME)
        created, resolved = upsert_glossary_term(
            path=p,
            source_text=source_text,
            target_text=target_text,
            ignore_case=bool(self.var_term_ignore_case.get()),
        )
        self.var_rules_file.set(resolved)
        self.var_term_search.set(source_text)
        self._record_recent_path("rules_file", resolved)
        self._refresh_term_hits()
        self._log(f"[terms] {'added' if created else 'updated'}: {source_text} => {target_text}\n")

    def _resolve_generic_rules_file_path(self) -> Optional[str]:
        path = self.var_generic_rules_file.get().strip()
        if not path:
            current = self.var_rules_file.get().strip()
            if current and Path(current).name.lower() != DEFAULT_GLOSSARY_FILE_NAME.lower():
                path = current
        if not path:
            path = str(generic_rules_file_path())
        try:
            resolved = ensure_glossary_json(path)
        except Exception as e:
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                f"{self._t('generic_rules_json_prepare_failed', default='Failed to prepare generic replacement rules JSON:')}\n{e}",
            )
            return None
        self.var_generic_rules_file.set(resolved)
        self._set_path_with_history("rules_file", self.var_rules_file, resolved)
        return resolved

    def run_term_upsert_generic(self):
        source_text = self.var_term_source.get().strip()
        target_text = self.var_term_target.get().strip()
        if not source_text:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("term_source_text_input", default="Enter a term (source text) first!"))
            return
        p = self._resolve_generic_rules_file_path()
        if not p:
            return
        created, resolved = upsert_glossary_term(
            path=p,
            source_text=source_text,
            target_text=target_text,
            ignore_case=bool(self.var_term_ignore_case.get()),
        )
        self.var_rules_file.set(resolved)
        self.var_term_search.set(source_text)
        self._record_recent_path("rules_file", resolved)
        self._refresh_term_hits()
        self._log(f"[rules-generic] {'added' if created else 'updated'}: {source_text} => {target_text}\n")

    def _open_rules_file_in_editor(self):
        scope = self._normalize_rules_scope(self._rules_scope_current)
        if scope == "mod":
            p = self._mod_rules_file_path()
            if not p:
                messagebox.showerror(self._t("error_msg", default="Error"), self._t("translated_mod_dir_set_first_please_set", default="Set the translation mod folder first!"))
                return
            p = ensure_glossary_json(p)
        else:
            p = self._resolve_generic_rules_file_path()
        if not p:
            return
        try:
            if hasattr(os, "startfile"):
                os.startfile(p)  # type: ignore[attr-defined]
            else:
                messagebox.showinfo(
                    self._t("info_msg", default="Info"),
                    f"{self._t('env_auto_open_not_supported', default='This environment cannot open it automatically.')}\n{p}",
                )
        except Exception as e:
            messagebox.showerror(
                self._t("error_msg", default="Error"),
                f"{self._t('rules_json_open_failed', default='Failed to open rules JSON:')}\n{e}",
            )
