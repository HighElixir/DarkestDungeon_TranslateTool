from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, List

from lxml import etree as ET


def find_language(root: ET._Element, lang_id: str) -> ET._Element:
    el = root.xpath(f".//language[@id='{lang_id}']")
    if not el:
        raise ValueError(f"language id='{lang_id}' not found")
    return el[0]


def iter_entries_with_id(lang_el: ET._Element) -> Iterable[ET._Element]:
    return lang_el.xpath(".//entry[@id]")


def build_ids_set(lang_el: ET._Element) -> set[str]:
    ids: set[str] = set()
    for entry in iter_entries_with_id(lang_el):
        sid = entry.get("id")
        if sid:
            ids.add(sid)
    return ids


def build_texts_by_id_in_order(lang_el: ET._Element) -> Dict[str, List[str]]:
    mapping = defaultdict(list)
    for entry in iter_entries_with_id(lang_el):
        sid = entry.get("id")
        if sid:
            mapping[sid].append(entry.text or "")
    return mapping
