from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from ..core.xml import find_language, iter_entries_with_id, load_tree


@dataclass
class CompareRow:
    sid: str
    occurrence: int
    source_text: str
    target_text: str
    status: str  # same | different | missing_target | missing_source


def _build_texts_by_id_in_order(file_path: str, lang: str) -> Dict[str, List[str]]:
    tree = load_tree(file_path)
    lang_el = find_language(tree.getroot(), lang)
    mapping: Dict[str, List[str]] = {}
    for entry in iter_entries_with_id(lang_el):
        sid = entry.get("id")
        if not sid:
            continue
        mapping.setdefault(sid, []).append(entry.text or "")
    return mapping


def build_compare_rows(
    source_file: str,
    source_lang: str,
    target_file: str,
    target_lang: str,
    filter_text: str = "",
    limit: Optional[int] = None,
) -> List[CompareRow]:
    src_map = _build_texts_by_id_in_order(source_file, source_lang)
    tgt_map = _build_texts_by_id_in_order(target_file, target_lang)

    rows: List[CompareRow] = []
    added = 0

    for sid, src_list in src_map.items():
        tgt_list = tgt_map.get(sid, [])
        for i, src_txt in enumerate(src_list, start=1):
            tgt_txt = tgt_list[i - 1] if i - 1 < len(tgt_list) else ""
            if i - 1 >= len(tgt_list):
                status = "missing_target"
            elif src_txt == tgt_txt:
                status = "same"
            else:
                status = "different"

            row = CompareRow(
                sid=sid,
                occurrence=i,
                source_text=src_txt,
                target_text=tgt_txt,
                status=status,
            )
            if _matches_filter(row, filter_text):
                rows.append(row)
                added += 1
                if limit and added >= limit:
                    return rows

    for sid, tgt_list in tgt_map.items():
        src_count = len(src_map.get(sid, []))
        if len(tgt_list) <= src_count:
            continue
        for i in range(src_count + 1, len(tgt_list) + 1):
            row = CompareRow(
                sid=sid,
                occurrence=i,
                source_text="",
                target_text=tgt_list[i - 1],
                status="missing_source",
            )
            if _matches_filter(row, filter_text):
                rows.append(row)
                added += 1
                if limit and added >= limit:
                    return rows

    return rows


def _matches_filter(row: CompareRow, filter_text: str) -> bool:
    needle = filter_text.strip().lower()
    if not needle:
        return True
    return (
        needle in row.sid.lower()
        or needle in row.source_text.lower()
        or needle in row.target_text.lower()
        or needle in row.status.lower()
    )
