from __future__ import annotations

from collections import defaultdict
from typing import List, Optional, Tuple

from lxml import etree as ET

from ...core.xml import find_language, iter_entries_with_id, load_tree, write_tree


def do_update(
    source_file: str,
    source_lang: str,
    target_file: str,
    target_lang: str,
    mismatch_policy: str = "min",
    wrap_cdata: bool = True,
    out_file: Optional[str] = None,
    progress_cb=None,
) -> Tuple[int, int, List[Tuple[str, int, int]]]:
    if mismatch_policy not in ("min", "reuse_last"):
        raise ValueError("mismatch_policy must be 'min' or 'reuse_last'")

    src_tree = load_tree(source_file)
    src_lang_el = find_language(src_tree.getroot(), source_lang)

    tgt_tree = load_tree(target_file)
    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)

    src_map = defaultdict(list)
    for entry in iter_entries_with_id(src_lang_el):
        sid = entry.get("id")
        if sid:
            src_map[sid].append(entry)

    tgt_map = defaultdict(list)
    for entry in iter_entries_with_id(tgt_lang_el):
        sid = entry.get("id")
        if sid:
            tgt_map[sid].append(entry)

    updated = 0
    skipped = 0
    mismatched: List[Tuple[str, int, int]] = []

    keys = list(tgt_map.keys())
    total = len(keys)
    done = 0

    for sid in keys:
        done += 1
        if progress_cb and (done == 1 or done % 200 == 0 or done == total):
            progress_cb(done, total, f"update: updating ids... ({done}/{total})")

        tgt_entries = tgt_map[sid]
        src_entries = src_map.get(sid)
        if not src_entries:
            continue

        src_texts = [(e.text or "") for e in src_entries]
        sc = len(src_texts)
        tc = len(tgt_entries)

        if sc != tc:
            mismatched.append((sid, sc, tc))

        if mismatch_policy == "min":
            n = min(sc, tc)
            for i in range(n):
                txt = src_texts[i]
                tgt_entries[i].text = ET.CDATA(txt) if wrap_cdata else txt
                updated += 1
            skipped += tc - n
        else:
            for i in range(tc):
                txt = src_texts[i] if i < sc else src_texts[-1]
                tgt_entries[i].text = ET.CDATA(txt) if wrap_cdata else txt
                updated += 1

    dest = out_file if out_file else target_file
    write_tree(tgt_tree, dest)
    return updated, skipped, mismatched
