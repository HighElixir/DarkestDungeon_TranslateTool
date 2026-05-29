from .autocp import run_autocp_localization
from .xml_tasks import do_comment, do_common, do_fill_source_order_with_report, do_update, insert_missing_target_entries

__all__ = [
    "run_autocp_localization",
    "do_comment",
    "do_common",
    "do_fill_source_order_with_report",
    "insert_missing_target_entries",
    "do_update",
]
