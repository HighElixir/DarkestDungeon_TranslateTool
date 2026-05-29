from __future__ import annotations

from collections import defaultdict
from typing import Optional, Tuple

from lxml import etree as ET

from ...core.xml import (
    ORIGINAL_COMMENT_PREFIX,
    build_texts_by_id_in_order,
    detect_eol,
    find_language,
    iter_entries_with_id,
    load_tree,
    make_safe_xml_comment,
    prev_sibling_is_original_comment,
    write_tree,
)


def do_comment(
    source_file: str,
    source_lang: str,
    target_file: str,
    target_lang: str,
    mismatch_policy: str = "min",
    out_file: Optional[str] = None,
    progress_cb=None,
) -> Tuple[int, int, int, int]:
    if mismatch_policy not in ("min", "reuse_last"):
        raise ValueError("mismatch_policy must be 'min' or 'reuse_last'")

    eol = detect_eol(target_file)

    src_tree = load_tree(source_file)
    src_lang_el = find_language(src_tree.getroot(), source_lang)
    src_texts_by_id = build_texts_by_id_in_order(src_lang_el)

    tgt_tree = load_tree(target_file)
    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)

    entries = list(iter_entries_with_id(tgt_lang_el))
    total = len(entries)
    done = 0

    seen_index = defaultdict(int)

    def leading_eols(s: str, detected_eol: str) -> int:
        n = 0
        while s.startswith(detected_eol):
            n += 1
            s = s[len(detected_eol) :]
        return n

    inserted = 0
    skipped_no_source = 0
    skipped_mismatch = 0
    skipped_already = 0

    for entry in entries:
        done += 1
        if progress_cb and (done == 1 or done % 400 == 0 or done == total):
            progress_cb(done, total, f"comment: processing entries... ({done}/{total})")

        sid = entry.get("id")
        if not sid:
            continue

        if prev_sibling_is_original_comment(entry):
            skipped_already += 1
            seen_index[sid] += 1
            continue

        src_list = src_texts_by_id.get(sid)
        if not src_list:
            skipped_no_source += 1
            seen_index[sid] += 1
            continue

        i = seen_index[sid]
        if i < len(src_list):
            src_text = src_list[i]
        else:
            if mismatch_policy == "reuse_last":
                src_text = src_list[-1]
            else:
                skipped_mismatch += 1
                seen_index[sid] += 1
                continue

        parent = entry.getparent()
        idx = parent.index(entry)

        if idx == 0:
            before_ws = parent.text or ""
            parent.text = ""
            prev_node = None
        else:
            prev_node = parent[idx - 1]
            before_ws = prev_node.tail or ""
            prev_node.tail = ""

        if "\n" in before_ws:
            indent = before_ws.split("\n")[-1].replace("\r", "")
        else:
            indent = ""

        eol_count = leading_eols(before_ws, eol)
        prefix_eols = max(2, eol_count)
        before_comment_ws = (eol * prefix_eols) + indent
        after_comment_ws = eol + indent

        comment_text = f"{ORIGINAL_COMMENT_PREFIX}{make_safe_xml_comment(src_text)}"
        comment_node = ET.Comment(comment_text)

        parent.insert(idx, comment_node)

        if idx == 0:
            parent.text = before_comment_ws
        else:
            prev_node.tail = before_comment_ws

        comment_node.tail = after_comment_ws

        inserted += 1
        seen_index[sid] += 1

    dest = out_file if out_file else target_file
    write_tree(tgt_tree, dest)
    return inserted, skipped_no_source, skipped_mismatch, skipped_already
