from __future__ import annotations

from pathlib import Path

from lxml import etree as ET


def load_tree(xml_path: str | Path) -> ET._ElementTree:
    parser = ET.XMLParser(strip_cdata=False, remove_blank_text=False)
    return ET.parse(str(xml_path), parser)


def write_tree(tree: ET._ElementTree, out_path: str | Path) -> None:
    tree.write(
        str(out_path),
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=False,
    )


def detect_eol(path: str | Path) -> str:
    p = Path(path)
    try:
        s = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        s = p.read_text(encoding="utf-8-sig")
    return "\r\n" if "\r\n" in s else "\n"
