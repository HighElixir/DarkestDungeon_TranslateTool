from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from ...core.xml import build_ids_set, find_language, iter_entries_with_id, load_tree


def do_common(
    source_file: str,
    source_lang: str,
    target_file: str,
    target_lang: str,
    out_path: Optional[str] = None,
) -> Tuple[int, List[str]]:
    src_tree = load_tree(source_file)
    src_lang_el = find_language(src_tree.getroot(), source_lang)
    src_ids = build_ids_set(src_lang_el)

    tgt_tree = load_tree(target_file)
    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)

    common_ids: List[str] = []
    seen = set()
    for entry in iter_entries_with_id(tgt_lang_el):
        sid = entry.get("id")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        if sid in src_ids:
            common_ids.append(sid)

    if out_path:
        Path(out_path).write_text("\n".join(common_ids), encoding="utf-8")

    return len(common_ids), common_ids
