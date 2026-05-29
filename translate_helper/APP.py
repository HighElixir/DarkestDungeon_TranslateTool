from .gui import App
from .main import main
from .operations import (
    do_comment,
    do_common,
    do_fill_source_order_with_report,
    do_update,
    run_autocp_localization,
)

__all__ = [
    "App",
    "main",
    "do_common",
    "do_fill_source_order_with_report",
    "do_comment",
    "do_update",
    "run_autocp_localization",
]


if __name__ == "__main__":
    main()
