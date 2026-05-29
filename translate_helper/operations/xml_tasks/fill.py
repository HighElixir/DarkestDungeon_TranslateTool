from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Dict, Optional, Tuple

from ...core.xml import find_language, iter_entries_with_id, load_tree, write_tree


def do_fill_source_order_with_report(
    source_file: str,
    source_lang: str,
    target_file: str,
    target_lang: str,
    out_file: Optional[str],
    report_file: Optional[str],
    progress_cb=None,  # progress_cb(done:int, total:int, message:str)
) -> Tuple[int, Dict[str, int]]:
    src_tree = load_tree(source_file)
    src_lang_el = find_language(src_tree.getroot(), source_lang)

    tgt_tree = load_tree(target_file)
    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)

    tgt_counts = defaultdict(int)
    for entry in iter_entries_with_id(tgt_lang_el):
        sid = entry.get("id")
        if sid:
            tgt_counts[sid] += 1

    src_seen = defaultdict(int)
    src_entries = list(iter_entries_with_id(src_lang_el))
    total = len(src_entries)
    done = 0

    added_total = 0
    added_by_id = defaultdict(int)

    for src_entry in src_entries:
        sid = src_entry.get("id")
        done += 1

        if progress_cb and (done == 1 or done % 200 == 0 or done == total):
            progress_cb(done, total, f"fill: scanning source entries... ({done}/{total})")

        if not sid:
            continue

        src_seen[sid] += 1
        want_index = src_seen[sid]

        if tgt_counts[sid] >= want_index:
            continue

        tgt_lang_el.append(deepcopy(src_entry))
        tgt_counts[sid] += 1
        added_total += 1
        added_by_id[sid] += 1

    dest = out_file if out_file else target_file
    write_tree(tgt_tree, dest)

    if report_file:
        lines = []
        lines.append(f"source_file: {source_file}")
        lines.append(f"target_file: {target_file}")
        lines.append(f"output_file: {dest}")
        lines.append("")
        lines.append(f"added_total: {added_total}")
        lines.append("")
        lines.append("added_by_id:")
        for sid, n in sorted(added_by_id.items(), key=lambda x: (-x[1], x[0])):
            lines.append(f"{sid}\t{n}")
        Path(report_file).write_text("\n".join(lines), encoding="utf-8")

    return added_total, dict(added_by_id)
