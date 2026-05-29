from __future__ import annotations

import argparse
import sys
from typing import List

from .compare_data import POCCompareRow, collect_compare_rows_from_mods, filter_rows


def _short_text(text: str, limit: int = 90) -> str:
    s = (text or "").replace("\r", " ").replace("\n", " ")
    if len(s) <= limit:
        return s
    return s[: limit - 3] + "..."


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="wxPython LC_VIRTUAL compare list PoC")
    p.add_argument("--source-mod", required=True, help="source mod directory")
    p.add_argument("--target-mod", required=True, help="target mod directory")
    p.add_argument("--source-lang", default="english")
    p.add_argument("--target-lang", default="japanese")
    p.add_argument("--max-rows", type=int, default=50000)
    p.add_argument("--per-file-limit", type=int, default=3000)
    return p


def run(argv: List[str] | None = None) -> int:
    try:
        import wx
    except Exception:
        print("wxPython is not installed. Run: pip install wxPython")
        return 2

    args = _build_arg_parser().parse_args(argv)
    rows = collect_compare_rows_from_mods(
        source_mod_dir=args.source_mod,
        target_mod_dir=args.target_mod,
        source_lang=args.source_lang,
        target_lang=args.target_lang,
        max_rows=args.max_rows,
        per_file_limit=args.per_file_limit,
    )

    class VirtualCompareList(wx.ListCtrl):
        def __init__(self, parent):
            super().__init__(parent, style=wx.LC_REPORT | wx.LC_VIRTUAL | wx.BORDER_THEME)
            self.InsertColumn(0, "file", width=180)
            self.InsertColumn(1, "id#idx", width=240)
            self.InsertColumn(2, "source", width=380)
            self.InsertColumn(3, "target", width=380)
            self.InsertColumn(4, "status", width=120)
            self._rows: List[POCCompareRow] = []

        def set_rows(self, data: List[POCCompareRow]) -> None:
            self._rows = data
            self.SetItemCount(len(data))
            self.Refresh()

        def OnGetItemText(self, item: int, col: int) -> str:
            r = self._rows[item]
            if col == 0:
                return r.file_name
            if col == 1:
                return f"{r.sid}#{r.occurrence}"
            if col == 2:
                return _short_text(r.source_text)
            if col == 3:
                return _short_text(r.target_text)
            return r.status

    class Frame(wx.Frame):
        def __init__(self):
            super().__init__(None, title="wxPython LC_VIRTUAL Compare PoC", size=(1400, 820))
            panel = wx.Panel(self)
            root = wx.BoxSizer(wx.VERTICAL)
            top = wx.BoxSizer(wx.HORIZONTAL)
            top.Add(wx.StaticText(panel, label="filter"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
            self.filter_text = wx.TextCtrl(panel)
            top.Add(self.filter_text, 1, wx.EXPAND | wx.RIGHT, 8)
            self.info = wx.StaticText(panel, label="")
            top.Add(self.info, 0, wx.ALIGN_CENTER_VERTICAL)
            root.Add(top, 0, wx.EXPAND | wx.ALL, 8)

            self.list_ctrl = VirtualCompareList(panel)
            root.Add(self.list_ctrl, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
            panel.SetSizer(root)

            self.all_rows = list(rows)
            self.view_rows = list(rows)
            self.list_ctrl.set_rows(self.view_rows)
            self.info.SetLabel(f"rows={len(self.view_rows)}")

            self.filter_text.Bind(wx.EVT_TEXT, self.on_filter_changed)

        def on_filter_changed(self, _event):
            needle = self.filter_text.GetValue()
            self.view_rows = filter_rows(self.all_rows, needle)
            self.list_ctrl.set_rows(self.view_rows)
            self.info.SetLabel(f"rows={len(self.view_rows)} / all={len(self.all_rows)}")

    app = wx.App(False)
    frame = Frame()
    frame.Show()
    app.MainLoop()
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))

