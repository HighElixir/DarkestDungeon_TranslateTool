from .core.xml import (
    build_ids_set,
    build_texts_by_id_in_order,
    detect_eol,
    find_language,
    iter_entries_with_id,
    load_tree,
    make_safe_xml_comment,
    prev_sibling_is_original_comment,
    write_tree,
)

__all__ = [
    "load_tree",
    "write_tree",
    "find_language",
    "iter_entries_with_id",
    "build_ids_set",
    "build_texts_by_id_in_order",
    "make_safe_xml_comment",
    "prev_sibling_is_original_comment",
    "detect_eol",
]
