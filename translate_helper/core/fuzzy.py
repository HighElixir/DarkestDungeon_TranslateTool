from __future__ import annotations

from typing import Iterable, List

try:
    from rapidfuzz import fuzz as _rf_fuzz  # type: ignore
except Exception:
    _rf_fuzz = None


RAPIDFUZZ_AVAILABLE = _rf_fuzz is not None


def text_match_score(needle: str, text: str) -> float:
    q = (needle or "").strip().lower()
    t = (text or "").strip().lower()
    if not q:
        return 100.0
    if not t:
        return 0.0
    if q in t:
        return 100.0
    if not RAPIDFUZZ_AVAILABLE:
        return 0.0
    return float(max(_rf_fuzz.partial_ratio(q, t), _rf_fuzz.token_set_ratio(q, t)))


def best_text_score(needle: str, texts: Iterable[str]) -> float:
    best = 0.0
    for text in texts:
        score = text_match_score(needle, text)
        if score > best:
            best = score
            if best >= 100.0:
                return best
    return best


def filter_strings(values: Iterable[str], needle: str, threshold: float = 70.0) -> List[str]:
    q = (needle or "").strip()
    items = list(values)
    if not q:
        return items
    scored = []
    for idx, value in enumerate(items):
        score = text_match_score(q, value)
        if score >= threshold:
            scored.append((-score, idx, value))
    scored.sort()
    return [value for _, _, value in scored]

