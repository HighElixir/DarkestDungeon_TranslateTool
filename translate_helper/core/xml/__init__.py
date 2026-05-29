from .comments import ORIGINAL_COMMENT_PREFIX, make_safe_xml_comment, prev_sibling_is_original_comment
from .io import detect_eol, load_tree, write_tree
from .language import (
    build_ids_set,
    build_texts_by_id_in_order,
    find_language,
    iter_entries_with_id,
)

__all__ = [
    "load_tree",
    "write_tree",
    "detect_eol",
    "find_language",
    "iter_entries_with_id",
    "build_ids_set",
    "build_texts_by_id_in_order",
    "ORIGINAL_COMMENT_PREFIX",
    "make_safe_xml_comment",
    "prev_sibling_is_original_comment",
]
