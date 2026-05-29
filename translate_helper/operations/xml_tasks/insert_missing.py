"""Insert missing target entries into the target XML at source-order positions."""
from __future__ import annotations

import shutil
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from lxml import etree as ET

from ...core.xml import find_language, iter_entries_with_id, load_tree, write_tree


# (sid, occurrence) pair identifying one entry
_EntryKey = Tuple[str, int]


def insert_missing_target_entries(
    target_file: str,
    source_file: str,
    target_lang: str,
    source_lang: str,
    entries_to_insert: Optional[Set[_EntryKey]] = None,
    *,
    backup: bool = True,
    out_file: Optional[str] = None,
) -> Tuple[int, List[str]]:
    """Insert missing entries into *target_file* at source-order positions.

    Parameters
    ----------
    entries_to_insert:
        Set of ``(sid, occurrence)`` pairs to insert.  ``None`` means *all*
        entries present in *source_file* but absent from *target_file*.
    backup:
        When writing in-place, copy the original to ``<target>.bak`` first.
    out_file:
        Write to this path instead of overwriting *target_file*.

    Returns
    -------
    ``(inserted_count, warning_messages)``
    """
    src_tree = load_tree(source_file)
    src_lang_el = find_language(src_tree.getroot(), source_lang)
    tgt_tree = load_tree(target_file)
    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)

    # Build source ordered entries
    src_ordered: List[Tuple[str, int, ET._Element]] = []
    _src_seen: Dict[str, int] = {}
    for entry in iter_entries_with_id(src_lang_el):
        sid = str(entry.get("id") or "").strip()
        if not sid:
            continue
        _src_seen[sid] = _src_seen.get(sid, 0) + 1
        src_ordered.append((sid, _src_seen[sid], entry))

    # Build target entry count per (sid, occ)
    tgt_present: Set[_EntryKey] = set()
    _tgt_seen: Dict[str, int] = {}
    # Also track the actual lxml elements for position lookup
    tgt_entry_elements: List[Tuple[_EntryKey, ET._Element]] = []
    for entry in iter_entries_with_id(tgt_lang_el):
        sid = str(entry.get("id") or "").strip()
        if not sid:
            continue
        _tgt_seen[sid] = _tgt_seen.get(sid, 0) + 1
        key: _EntryKey = (sid, _tgt_seen[sid])
        tgt_present.add(key)
        tgt_entry_elements.append((key, entry))

    # Build a quick index: _EntryKey → element (first occurrence wins for position)
    tgt_key_to_el: Dict[_EntryKey, ET._Element] = {k: el for k, el in tgt_entry_elements}

    # Determine which entries to insert
    if entries_to_insert is None:
        to_insert = set()
        _chk_seen: Dict[str, int] = {}
        for sid, occ, _ in src_ordered:
            if (sid, occ) not in tgt_present:
                to_insert.add((sid, occ))
    else:
        to_insert = set(entries_to_insert)

    if not to_insert:
        return 0, []

    warnings: List[str] = []
    inserted = 0

    # Process source entries in order; insert each missing one right after
    # the most recent preceding target element (anchor).
    anchor_el: Optional[ET._Element] = None  # last target element we've passed

    for sid, occ, src_el in src_ordered:
        key: _EntryKey = (sid, occ)
        if key in tgt_present:
            # Advance anchor to this existing element
            anchor_el = tgt_key_to_el[key]
        elif key in to_insert:
            new_el = deepcopy(src_el)
            # Seed inserted target entries with the source text for immediate editing.
            new_el.text = ET.CDATA(src_el.text or "")
            if anchor_el is not None:
                parent = anchor_el.getparent()
                if parent is None:
                    tgt_lang_el.append(new_el)
                else:
                    idx = list(parent).index(anchor_el)
                    parent.insert(idx + 1, new_el)
            else:
                # No anchor yet → prepend at start of language block
                tgt_lang_el.insert(0, new_el)
            # Update anchor and tgt_present so subsequent entries land correctly
            anchor_el = new_el
            tgt_present.add(key)
            tgt_key_to_el[key] = new_el
            inserted += 1

    dest = out_file if out_file else target_file
    if dest == target_file and backup:
        bak = Path(target_file).with_suffix(Path(target_file).suffix + ".bak")
        try:
            shutil.copy2(target_file, str(bak))
        except Exception as e:
            warnings.append(f"backup failed: {e}")

    write_tree(tgt_tree, dest)
    return inserted, warnings
