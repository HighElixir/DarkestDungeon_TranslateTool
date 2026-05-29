from __future__ import annotations

import argparse
import sys
from typing import List

from .compare_data import POCCompareRow, collect_compare_rows_from_mods, filter_rows


def _short_text(text: str, limit: int = 100) -> str:
    s = (text or "").replace("\r", " ").replace("\n", " ")
    if len(s) <= limit:
        return s
    return s[: limit - 3] + "..."


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Dear PyGui compare view PoC")
    p.add_argument("--source-mod", required=True, help="source mod directory")
    p.add_argument("--target-mod", required=True, help="target mod directory")
    p.add_argument("--source-lang", default="english")
    p.add_argument("--target-lang", default="japanese")
    p.add_argument("--max-rows", type=int, default=30000)
    p.add_argument("--per-file-limit", type=int, default=3000)
    p.add_argument("--visible-limit", type=int, default=6000)
    return p


def run(argv: List[str] | None = None) -> int:
    try:
        import dearpygui.dearpygui as dpg
    except Exception:
        print("dearpygui is not installed. Run: pip install dearpygui")
        return 2

    args = _build_arg_parser().parse_args(argv)
    all_rows = collect_compare_rows_from_mods(
        source_mod_dir=args.source_mod,
        target_mod_dir=args.target_mod,
        source_lang=args.source_lang,
        target_lang=args.target_lang,
        max_rows=args.max_rows,
        per_file_limit=args.per_file_limit,
    )
    filtered_rows = list(all_rows)

    def render_table_rows(rows: List[POCCompareRow]) -> None:
        dpg.delete_item("cmp_table", children_only=True)
        view = rows[: max(100, args.visible_limit)]
        for r in view:
            with dpg.table_row(parent="cmp_table"):
                dpg.add_text(r.file_name)
                dpg.add_text(f"{r.sid}#{r.occurrence}")
                dpg.add_text(_short_text(r.source_text))
                dpg.add_text(_short_text(r.target_text))
                dpg.add_text(r.status)
        dpg.set_value("rows_info", f"rows={len(rows)} / view={len(view)} / all={len(all_rows)}")

    def on_filter_changed() -> None:
        nonlocal filtered_rows
        needle = dpg.get_value("filter_input")
        filtered_rows = filter_rows(all_rows, needle)
        render_table_rows(filtered_rows)

    dpg.create_context()
    dpg.create_viewport(title="Dear PyGui Compare PoC", width=1650, height=920)
    with dpg.window(label="Compare", width=1620, height=880):
        dpg.add_text("GPU-accelerated compare table PoC")
        dpg.add_input_text(
            tag="filter_input",
            label="filter",
            width=800,
            callback=lambda: on_filter_changed(),
        )
        dpg.add_text("", tag="rows_info")
        with dpg.table(
            tag="cmp_table",
            header_row=True,
            row_background=True,
            borders_innerH=True,
            borders_outerH=True,
            borders_innerV=True,
            borders_outerV=True,
            policy=dpg.mvTable_SizingStretchProp,
            scrollY=True,
            height=-1,
        ):
            dpg.add_table_column(label="file")
            dpg.add_table_column(label="id#idx")
            dpg.add_table_column(label="source")
            dpg.add_table_column(label="target")
            dpg.add_table_column(label="status")

    render_table_rows(filtered_rows)
    dpg.setup_dearpygui()
    dpg.show_viewport()
    dpg.start_dearpygui()
    dpg.destroy_context()
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))

