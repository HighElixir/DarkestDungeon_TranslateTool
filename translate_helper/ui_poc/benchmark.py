from __future__ import annotations

import math
import time
from typing import Dict, List

from .compare_data import POCCompareRow, collect_compare_rows_from_mods, filter_rows


def run_compare_benchmark(
    *,
    source_mod_dir: str,
    target_mod_dir: str,
    source_lang: str,
    target_lang: str,
    target_rows: int = 100000,
    view_rows: int = 3000,
    per_file_limit: int = 6000,
) -> Dict[str, object]:
    started = time.perf_counter()
    rows = collect_compare_rows_from_mods(
        source_mod_dir=source_mod_dir,
        target_mod_dir=target_mod_dir,
        source_lang=source_lang,
        target_lang=target_lang,
        max_rows=max(100, int(target_rows)),
        per_file_limit=max(200, int(per_file_limit)),
    )
    collect_sec = time.perf_counter() - started
    if not rows:
        raise ValueError("benchmark rows are empty")

    expand_started = time.perf_counter()
    expanded: List[POCCompareRow]
    if len(rows) >= target_rows:
        expanded = rows[:target_rows]
    else:
        mul = int(math.ceil(float(target_rows) / float(len(rows))))
        expanded = (rows * mul)[:target_rows]
    expand_sec = time.perf_counter() - expand_started

    render_started = time.perf_counter()
    shown = expanded[: max(100, int(view_rows))]
    # Simulate UI mapping cost: tuple packing + line truncation.
    _ = [
        (
            r.file_name,
            f"{r.sid}#{r.occurrence}",
            (r.source_text or "")[:90],
            (r.target_text or "")[:90],
            r.status,
        )
        for r in shown
    ]
    render_sec = time.perf_counter() - render_started

    search_metrics: Dict[str, float] = {}
    for q in ("missing", "buff", "stress"):
        t0 = time.perf_counter()
        _hits = filter_rows(expanded, q)
        search_metrics[q] = time.perf_counter() - t0

    total_sec = time.perf_counter() - started
    return {
        "rows_loaded": len(rows),
        "rows_bench": len(expanded),
        "collect_sec": round(collect_sec, 6),
        "expand_sec": round(expand_sec, 6),
        "render_sec": round(render_sec, 6),
        "search_sec": {k: round(v, 6) for k, v in search_metrics.items()},
        "total_sec": round(total_sec, 6),
    }

