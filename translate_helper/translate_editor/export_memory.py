from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape

from lxml import etree as ET

from ..core.i18n import LocalizedError
from ..core.xml import ORIGINAL_COMMENT_PREFIX, find_language, iter_entries_with_id, load_tree


@dataclass
class MemoryRow:
    file_name: str
    sid: str
    occurrence: int
    source_text: str
    target_text: str
    target_lang: str


def collect_memory_rows_from_xml(
    xml_path: str,
    target_lang: Optional[str] = None,
) -> Tuple[str, List[MemoryRow]]:
    tree = load_tree(xml_path)
    root = tree.getroot()

    lang_el = None
    lang_id = ""
    if target_lang:
        lang_el = find_language(root, target_lang)
        lang_id = target_lang
    else:
        langs = root.xpath(".//language[@id]")
        if not langs:
            raise LocalizedError(
                "memory_language_id_not_found_in_xml",
                default="language[@id] が見つかりません: {path}",
                path=xml_path,
            )
        lang_el = langs[0]
        lang_id = str(lang_el.get("id") or "").strip()
        if not lang_id:
            raise LocalizedError(
                "memory_invalid_language_id_in_xml",
                default="language id が不正です: {path}",
                path=xml_path,
            )

    rows: List[MemoryRow] = []
    seen: Dict[str, int] = {}
    file_name = Path(xml_path).name

    for entry in iter_entries_with_id(lang_el):
        sid = str(entry.get("id") or "").strip()
        if not sid:
            continue
        seen[sid] = seen.get(sid, 0) + 1
        occ = seen[sid]

        source_text = _extract_source_from_comment(entry)
        target_text = entry.text or ""

        rows.append(
            MemoryRow(
                file_name=file_name,
                sid=sid,
                occurrence=occ,
                source_text=source_text,
                target_text=target_text,
                target_lang=lang_id,
            )
        )

    return lang_id, rows


def collect_memory_rows_from_mod_dir(
    mod_dir: str,
    xml_names: Optional[Sequence[str]] = None,
    target_lang: Optional[str] = None,
) -> List[MemoryRow]:
    mod = Path(mod_dir).resolve()
    loc = mod / "localization"
    if not loc.exists() or not loc.is_dir():
        raise LocalizedError(
            "memory_localization_folder_not_found",
            default="localization フォルダが見つかりません: {path}",
            path=loc,
        )

    if xml_names:
        xml_paths = [loc / name for name in xml_names]
    else:
        xml_paths = sorted(loc.glob("*.xml"))

    if not xml_paths:
        raise LocalizedError(
            "memory_xml_not_found_in_dir",
            default="XML が見つかりません: {path}",
            path=loc,
        )

    all_rows: List[MemoryRow] = []
    for p in xml_paths:
        if not p.exists():
            raise LocalizedError(
                "memory_xml_not_found",
                default="XML が見つかりません: {path}",
                path=p,
            )
        _, rows = collect_memory_rows_from_xml(str(p), target_lang=target_lang)
        all_rows.extend(rows)
    return all_rows


def collect_memory_rows_from_mod_pair(
    source_mod_dir: str,
    translated_mod_dir: str,
    xml_names: Optional[Sequence[str]] = None,
    source_lang: Optional[str] = None,
    target_lang: Optional[str] = None,
    skip_both_empty: bool = True,
) -> List[MemoryRow]:
    src_loc = _resolve_localization_dir(source_mod_dir)
    tgt_loc = _resolve_localization_dir(translated_mod_dir)

    if xml_names:
        names = list(xml_names)
    else:
        src_names = {p.name for p in src_loc.glob("*.xml")}
        tgt_names = {p.name for p in tgt_loc.glob("*.xml")}
        names = sorted(src_names & tgt_names)

    if not names:
        raise LocalizedError(
            "memory_common_xml_not_found",
            default="原語mod と 翻訳mod に共通のXMLがありません。\nそれぞれの localization フォルダを確認してください。",
        )

    rows: List[MemoryRow] = []
    for name in names:
        src_xml = src_loc / name
        tgt_xml = tgt_loc / name
        if not src_xml.exists() or not tgt_xml.exists():
            raise LocalizedError(
                "memory_xml_pair_not_found",
                default="XML ペアが見つかりません: {name}",
                name=name,
            )
        rows.extend(
            collect_memory_rows_from_xml_pair(
                source_xml=str(src_xml),
                translated_xml=str(tgt_xml),
                source_lang=source_lang,
                target_lang=target_lang,
                skip_both_empty=skip_both_empty,
            )
        )
    return rows


def collect_memory_rows_from_xml_pair(
    source_xml: str,
    translated_xml: str,
    source_lang: Optional[str] = None,
    target_lang: Optional[str] = None,
    skip_both_empty: bool = True,
) -> List[MemoryRow]:
    src_map = _build_texts_by_id_in_order(source_xml, lang_id=source_lang)
    tgt_lang, tgt_entries = _iter_target_entries(translated_xml, lang_id=target_lang)

    rows: List[MemoryRow] = []
    seen: Dict[str, int] = {}
    file_name = Path(translated_xml).name

    for sid, target_text in tgt_entries:
        seen[sid] = seen.get(sid, 0) + 1
        occ = seen[sid]
        src_list = src_map.get(sid, [])
        source_text = src_list[occ - 1] if occ - 1 < len(src_list) else ""

        if skip_both_empty and not source_text.strip() and not (target_text or "").strip():
            continue

        rows.append(
            MemoryRow(
                file_name=file_name,
                sid=sid,
                occurrence=occ,
                source_text=source_text,
                target_text=target_text or "",
                target_lang=tgt_lang,
            )
        )
    return rows


def write_memory_tsv(
    rows: Iterable[MemoryRow],
    out_path: str,
    include_header: bool = False,
) -> str:
    p = Path(out_path).resolve()
    lines: List[str] = []
    if include_header:
        lines.append("source\ttarget")
    for r in rows:
        cols = [
            _sanitize_tsv(r.source_text),
            _sanitize_tsv(r.target_text),
        ]
        lines.append("\t".join(cols))
    p.write_text("\n".join(lines), encoding="utf-8")
    return str(p)


def write_memory_tmx(
    rows: Sequence[MemoryRow],
    out_path: str,
    source_lang: str = "en",
) -> str:
    src = source_lang.strip() or "en"
    p = Path(out_path).resolve()

    lines: List[str] = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<tmx version="1.4">')
    lines.append(
        f'  <header creationtool="DDTranslateHelper" creationtoolversion="1.0" '
        f'datatype="PlainText" segtype="sentence" adminlang="en" srclang="{escape(src)}"/>'
    )
    lines.append("  <body>")
    for r in rows:
        tuid = escape(f"{r.file_name}:{r.sid}:{r.occurrence}")
        lines.append(f'    <tu tuid="{tuid}">')
        lines.append(f"      <prop type=\"x-file\">{escape(r.file_name)}</prop>")
        lines.append(f"      <prop type=\"x-id\">{escape(r.sid)}</prop>")
        lines.append(f"      <prop type=\"x-occurrence\">{r.occurrence}</prop>")
        lines.append(f'      <tuv xml:lang="{escape(src)}"><seg>{escape(r.source_text)}</seg></tuv>')
        lines.append(
            f'      <tuv xml:lang="{escape(r.target_lang)}"><seg>{escape(r.target_text)}</seg></tuv>'
        )
        lines.append("    </tu>")
    lines.append("  </body>")
    lines.append("</tmx>")

    p.write_text("\n".join(lines), encoding="utf-8")
    return str(p)


def _extract_source_from_comment(entry: ET._Element) -> str:
    prev = entry.getprevious()
    if prev is None:
        return ""
    if not isinstance(prev, ET._Comment):
        return ""
    txt = str(prev.text or "").strip()
    if txt.startswith(ORIGINAL_COMMENT_PREFIX):
        return txt[len(ORIGINAL_COMMENT_PREFIX) :]
    return ""


def _sanitize_tsv(s: str) -> str:
    return (s or "").replace("\r\n", "\\n").replace("\n", "\\n").replace("\t", " ")


def _resolve_localization_dir(mod_dir: str) -> Path:
    mod = Path(mod_dir).resolve()
    loc = mod / "localization"
    if not loc.exists() or not loc.is_dir():
        raise LocalizedError(
            "memory_localization_folder_not_found",
            default="localization フォルダが見つかりません: {path}",
            path=loc,
        )
    return loc


def _pick_language(root: ET._Element, lang_id: Optional[str]) -> Tuple[str, ET._Element]:
    if lang_id:
        el = find_language(root, lang_id)
        return lang_id, el
    langs = root.xpath(".//language[@id]")
    if not langs:
        raise LocalizedError(
            "memory_language_id_not_found",
            default="language[@id] が見つかりません",
        )
    el = langs[0]
    lid = str(el.get("id") or "").strip()
    if not lid:
        raise LocalizedError(
            "memory_invalid_language_id",
            default="language id が不正です",
        )
    return lid, el


def _build_texts_by_id_in_order(xml_path: str, lang_id: Optional[str]) -> Dict[str, List[str]]:
    tree = load_tree(xml_path)
    _, lang_el = _pick_language(tree.getroot(), lang_id)
    mapping: Dict[str, List[str]] = {}
    for entry in iter_entries_with_id(lang_el):
        sid = str(entry.get("id") or "").strip()
        if not sid:
            continue
        mapping.setdefault(sid, []).append(entry.text or "")
    return mapping


def _iter_target_entries(xml_path: str, lang_id: Optional[str]) -> Tuple[str, List[Tuple[str, str]]]:
    tree = load_tree(xml_path)
    lid, lang_el = _pick_language(tree.getroot(), lang_id)
    entries: List[Tuple[str, str]] = []
    for entry in iter_entries_with_id(lang_el):
        sid = str(entry.get("id") or "").strip()
        if not sid:
            continue
        entries.append((sid, entry.text or ""))
    return lid, entries
