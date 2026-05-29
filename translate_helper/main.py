from __future__ import annotations

try:
    # Package execution (python -m translate_helper.main / PyInstaller package context)
    from .gui import App
except ImportError:
    # Script-style execution fallback (no parent package)
    from translate_helper.gui import App


def main() -> None:
    App().mainloop()


if __name__ == "__main__":
    main()
