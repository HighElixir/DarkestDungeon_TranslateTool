from __future__ import annotations

from lxml import etree as ET

ORIGINAL_COMMENT_PREFIX = "\u539f\u6587\uff1a"


def make_safe_xml_comment(s: str) -> str:
    safe = (s or "").replace("--", "- -")
    if safe.endswith("-"):
        safe += " "
    return safe


def prev_sibling_is_original_comment(entry_el: ET._Element) -> bool:
    prev = entry_el.getprevious()
    if prev is None:
        return False
    if not isinstance(prev, ET._Comment):
        return False
    txt = (prev.text or "").strip()
    return txt.startswith(ORIGINAL_COMMENT_PREFIX)
