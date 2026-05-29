from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from ..translate_editor.compare import build_compare_rows


@dataclass
class POCCompareRow:
    file_name: str
    sid: str
    occurrence: int
    source_text: str
    target_text: str
    status: str


def collect_compare_rows_from_mods(
    *,
    source_mod_dir: str,
    target_mod_dir: str,
    source_lang: str,
    target_lang: str,
    max_rows: int = 20000,
    per_file_limit: int = 2000,
) -> List[POCCompareRow]:
    src_loc = (Path(source_mod_dir).resolve() / "localization").resolve()
    tgt_loc = (Path(target_mod_dir).resolve() / "localization").resolve()
    if not src_loc.exists() or not src_loc.is_dir():
        raise ValueError(f"source localization not found: {src_loc}")
    if not tgt_loc.exists() or not tgt_loc.is_dir():
        raise ValueError(f"target localization not found: {tgt_loc}")

    src_names = {p.name for p in src_loc.glob("*.xml")}
    tgt_names = {p.name for p in tgt_loc.glob("*.xml")}
    common_names = sorted(src_names & tgt_names)
    if not common_names:
        raise ValueError("no common xml files found under localization")

    rows: List[POCCompareRow] = []
    for xml_name in common_names:
        if len(rows) >= max_rows:
            break
        src_file = str((src_loc / xml_name).resolve())
        tgt_file = str((tgt_loc / xml_name).resolve())
        remain = max_rows - len(rows)
        part = build_compare_rows(
            source_file=src_file,
            source_lang=source_lang,
            target_file=tgt_file,
            target_lang=target_lang,
            limit=min(per_file_limit, remain),
        )
        for r in part:
            rows.append(
                POCCompareRow(
                    file_name=xml_name,
                    sid=r.sid,
                    occurrence=r.occurrence,
                    source_text=r.source_text,
                    target_text=r.target_text,
                    status=r.status,
                )
            )
    return rows


def filter_rows(rows: List[POCCompareRow], needle: str) -> List[POCCompareRow]:
    q = str(needle or "").strip().lower()
    if not q:
        return list(rows)
    out: List[POCCompareRow] = []
    for r in rows:
        if (
            q in r.file_name.lower()
            or q in r.sid.lower()
            or q in r.source_text.lower()
            or q in r.target_text.lower()
            or q in r.status.lower()
        ):
            out.append(r)
    return out

