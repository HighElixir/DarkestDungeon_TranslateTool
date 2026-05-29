from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

from lxml import etree as ET

from ..core.i18n import LocalizedError
from ..core.xml import find_language, iter_entries_with_id, load_tree, write_tree


@dataclass
class RuleDefinition:
    pattern: str
    replacement: str
    mode: str = "plain"  # plain | regex
    ignore_case: bool = False


@dataclass
class RulePreviewRow:
    sid: str
    before: str
    after: str
    changed_count: int


DEFAULT_GLOSSARY_FILE_NAME = "terminology.json"


def load_rule_definitions_from_json(path: str) -> List[RuleDefinition]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    raw_rules = data.get("rules", [])
    if not isinstance(raw_rules, list) or not raw_rules:
        raise LocalizedError(
            "rules_json_rules_array_missing",
            default="rules JSON に rules 配列がありません",
        )

    rules: List[RuleDefinition] = []
    for idx, item in enumerate(raw_rules, start=1):
        if not isinstance(item, dict):
            raise LocalizedError(
                "rules_json_item_must_be_object",
                default="rules[{index}] は object である必要があります",
                index=idx,
            )
        pattern = str(item.get("pattern", ""))
        if not pattern:
            raise LocalizedError(
                "rules_json_pattern_empty",
                default="rules[{index}] pattern が空です",
                index=idx,
            )
        replacement = str(item.get("replacement", ""))
        mode = str(item.get("mode", "plain")).strip().lower()
        ignore_case = bool(item.get("ignore_case", False))
        if mode not in ("plain", "regex"):
            raise LocalizedError(
                "rules_json_mode_invalid",
                default="rules[{index}] mode は plain/regex のみ対応です",
                index=idx,
            )
        rules.append(
            RuleDefinition(
                pattern=pattern,
                replacement=replacement,
                mode=mode,
                ignore_case=ignore_case,
            )
        )
    return rules


def preview_rules_on_target_xml(
    target_file: str,
    target_lang: str,
    rules: Sequence[RuleDefinition],
    limit: int = 200,
) -> List[RulePreviewRow]:
    tree = load_tree(target_file)
    lang_el = find_language(tree.getroot(), target_lang)

    rows: List[RulePreviewRow] = []
    for entry in iter_entries_with_id(lang_el):
        sid = entry.get("id")
        if not sid:
            continue
        before = entry.text or ""
        after, changed = _apply_rules(before, rules)
        if changed > 0:
            rows.append(
                RulePreviewRow(
                    sid=sid,
                    before=before,
                    after=after,
                    changed_count=changed,
                )
            )
            if len(rows) >= limit:
                break
    return rows


def apply_rules_to_target_xml(
    target_file: str,
    target_lang: str,
    rules: Sequence[RuleDefinition],
    out_file: str | None = None,
) -> Tuple[int, int, str]:
    tree = load_tree(target_file)
    lang_el = find_language(tree.getroot(), target_lang)

    changed_entries = 0
    total_replacements = 0
    for entry in iter_entries_with_id(lang_el):
        before = entry.text or ""
        after, changed = _apply_rules(before, rules)
        if changed <= 0:
            continue
        entry.text = ET.CDATA(after)
        changed_entries += 1
        total_replacements += changed

    dest = out_file if out_file else target_file
    write_tree(tree, dest)
    return changed_entries, total_replacements, str(Path(dest).resolve())


def recover_missing_cdata_in_target_xml(
    target_file: str,
    target_lang: str,
    out_file: str | None = None,
    include_empty: bool = False,
) -> Tuple[int, int, str]:
    tree = load_tree(target_file)
    lang_el = find_language(tree.getroot(), target_lang)

    wrapped_entries = 0
    scanned_entries = 0
    for entry in iter_entries_with_id(lang_el):
        scanned_entries += 1
        text = entry.text
        if text is None:
            if not include_empty:
                continue
            text = ""
        if not include_empty and text == "":
            continue
        if _entry_has_cdata(entry):
            continue
        entry.text = ET.CDATA(text)
        wrapped_entries += 1

    dest = out_file if out_file else target_file
    write_tree(tree, dest)
    return wrapped_entries, scanned_entries, str(Path(dest).resolve())


def _apply_rules(text: str, rules: Iterable[RuleDefinition]) -> Tuple[str, int]:
    cur = text
    changed_total = 0
    for rule in rules:
        if rule.mode == "regex":
            flags = re.IGNORECASE if rule.ignore_case else 0
            nxt, n = re.subn(rule.pattern, rule.replacement, cur, flags=flags)
        else:
            if rule.ignore_case:
                nxt, n = _replace_plain_ignore_case(cur, rule.pattern, rule.replacement)
            else:
                n = cur.count(rule.pattern)
                nxt = cur.replace(rule.pattern, rule.replacement)
        cur = nxt
        changed_total += n
    return cur, changed_total


def _replace_plain_ignore_case(text: str, old: str, new: str) -> Tuple[str, int]:
    if not old:
        return text, 0
    pattern = re.compile(re.escape(old), re.IGNORECASE)
    return pattern.subn(new, text)


def _entry_has_cdata(entry: ET._Element) -> bool:
    try:
        raw = ET.tostring(entry, encoding="unicode")
    except Exception:
        return False
    return "<![CDATA[" in raw


def resolve_glossary_json_path(
    translated_mod_dir: str,
    file_name: str = DEFAULT_GLOSSARY_FILE_NAME,
) -> str:
    mod = Path(translated_mod_dir).resolve()
    return str((mod / file_name).resolve())


def ensure_glossary_json(path: str) -> str:
    p = Path(path).resolve()
    if p.exists():
        return str(p)
    p.write_text(
        json.dumps({"rules": []}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return str(p)


def upsert_glossary_term(
    path: str,
    source_text: str,
    target_text: str,
    ignore_case: bool = False,
) -> Tuple[bool, str]:
    src = source_text.strip()
    if not src:
        raise LocalizedError(
            "glossary_source_text_empty",
            default="source_text が空です",
        )

    p = Path(ensure_glossary_json(path)).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    raw_rules = data.get("rules")
    if not isinstance(raw_rules, list):
        raw_rules = []

    created = True
    for item in raw_rules:
        if not isinstance(item, dict):
            continue
        if str(item.get("mode", "plain")).strip().lower() != "plain":
            continue
        if str(item.get("pattern", "")) != src:
            continue
        item["replacement"] = target_text
        item["mode"] = "plain"
        item["ignore_case"] = bool(ignore_case)
        created = False
        break

    if created:
        raw_rules.append(
            {
                "pattern": src,
                "replacement": target_text,
                "mode": "plain",
                "ignore_case": bool(ignore_case),
            }
        )

    data["rules"] = raw_rules
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return created, str(p)


def search_glossary_terms(path: str, needle: str = "", limit: int = 500) -> List[RuleDefinition]:
    p = Path(path)
    if not p.exists():
        return []
    rules = load_rule_definitions_from_json(str(p))
    q = needle.strip().lower()
    out: List[RuleDefinition] = []
    for r in rules:
        if r.mode != "plain":
            continue
        if q and q not in r.pattern.lower() and q not in r.replacement.lower():
            continue
        out.append(r)
        if len(out) >= limit:
            break
    return out
