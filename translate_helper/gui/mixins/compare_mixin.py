from __future__ import annotations

from tkinter import messagebox
from typing import List

from ...ui_poc.benchmark import run_compare_benchmark
from ...ui_poc.compare_data import collect_compare_rows_from_mods, filter_rows as filter_poc_rows


class CompareMixin:
    """PoC compare helpers for the GUI."""

    def _poc_view_limit_value(self) -> int:
        text = self.var_poc_view_limit.get().strip()
        try:
            n = int(float(text or "3000"))
        except Exception:
            n = 3000
        n = max(100, min(50000, n))
        self.var_poc_view_limit.set(str(n))
        return n

    def _poc_bench_rows_value(self) -> int:
        text = self.var_poc_bench_rows.get().strip()
        try:
            n = int(float(text or "100000"))
        except Exception:
            n = 100000
        n = max(1000, min(300000, n))
        self.var_poc_bench_rows.set(str(n))
        return n

    def _filtered_poc_rows(self) -> List[object]:
        needle = self.var_poc_filter.get().strip()
        rows = filter_poc_rows(self._poc_rows_all, needle)
        return rows

    def _refresh_poc_compare_preview(self) -> None:
        if not hasattr(self, "tv_poc_compare"):
            return
        self.tv_poc_compare.delete(*self.tv_poc_compare.get_children())
        limit = self._poc_view_limit_value()
        rows = self._filtered_poc_rows()
        for idx, r in enumerate(rows[:limit], start=1):
            sid_occ = f"{r.sid}#{r.occurrence}"
            self.tv_poc_compare.insert(
                "",
                "end",
                iid=f"poc{idx}",
                values=(
                    r.file_name,
                    sid_occ,
                    r.source_text.replace("\n", "\\n"),
                    r.target_text.replace("\n", "\\n"),
                    r.status,
                ),
            )
        self.var_poc_status.set(f"rows={len(rows)} / all={len(self._poc_rows_all)} / view={min(limit, len(rows))}")

    def _set_poc_compare_rows(self, rows: List[object]) -> None:
        self._poc_rows_all = list(rows)
        self._refresh_poc_compare_preview()

    def run_poc_load_compare(self) -> None:
        source_mod = self.var_source_mod_dir.get().strip()
        target_mod = self.var_translated_mod_dir.get().strip()
        source_lang = self.var_source_lang.get().strip()
        target_lang = self.var_target_lang.get().strip()
        if not source_mod or not target_mod:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_mod_translated_mod_please_set", default="Set source_mod / translated_mod first!"))
            return
        if not source_lang or not target_lang:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_lang_target_lang_please_set", default="Set source_lang / target_lang first!"))
            return
        view_limit = self._poc_view_limit_value()

        def task(progress_cb=None):
            _ = progress_cb
            self._ui_queue.put(("log", "\n[poc-compare] start\n"))
            rows = collect_compare_rows_from_mods(
                source_mod_dir=source_mod,
                target_mod_dir=target_mod,
                source_lang=source_lang,
                target_lang=target_lang,
                max_rows=max(5000, min(200000, view_limit * 30)),
                per_file_limit=max(1000, min(10000, view_limit * 2)),
            )
            self._ui_queue.put(("log", f"[poc-compare] rows={len(rows)}\n"))
            self._ui_queue.put(("log", "[poc-compare] done\n\n"))
            self.after(0, lambda: self._set_poc_compare_rows(rows))

        self._run_in_worker(task)

    def run_poc_compare_benchmark(self) -> None:
        source_mod = self.var_source_mod_dir.get().strip()
        target_mod = self.var_translated_mod_dir.get().strip()
        source_lang = self.var_source_lang.get().strip()
        target_lang = self.var_target_lang.get().strip()
        if not source_mod or not target_mod:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_mod_translated_mod_please_set", default="Set source_mod / translated_mod first!"))
            return
        if not source_lang or not target_lang:
            messagebox.showerror(self._t("error_msg", default="Error"), self._t("source_lang_target_lang_please_set", default="Set source_lang / target_lang first!"))
            return
        target_rows = self._poc_bench_rows_value()
        view_rows = self._poc_view_limit_value()

        def task(progress_cb=None):
            _ = progress_cb
            self._ui_queue.put(("log", "\n[poc-bench] start\n"))
            result = run_compare_benchmark(
                source_mod_dir=source_mod,
                target_mod_dir=target_mod,
                source_lang=source_lang,
                target_lang=target_lang,
                target_rows=target_rows,
                view_rows=view_rows,
            )
            self._ui_queue.put(("log", f"[poc-bench] rows_loaded={result.get('rows_loaded')}\n"))
            self._ui_queue.put(("log", f"[poc-bench] rows_bench={result.get('rows_bench')}\n"))
            self._ui_queue.put(("log", f"[poc-bench] collect_sec={result.get('collect_sec')}\n"))
            self._ui_queue.put(("log", f"[poc-bench] expand_sec={result.get('expand_sec')}\n"))
            self._ui_queue.put(("log", f"[poc-bench] render_sec={result.get('render_sec')}\n"))
            search = result.get("search_sec", {})
            if isinstance(search, dict):
                for k, v in search.items():
                    self._ui_queue.put(("log", f"[poc-bench] search_sec[{k}]={v}\n"))
            self._ui_queue.put(("log", f"[poc-bench] total_sec={result.get('total_sec')}\n"))
            self._ui_queue.put(("log", "[poc-bench] done\n\n"))

        self._run_in_worker(task)
