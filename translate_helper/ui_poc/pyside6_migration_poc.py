from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .compare_data import POCCompareRow, collect_compare_rows_from_mods


def _short_text(text: str, limit: int = 140) -> str:
    s = (text or "").replace("\r", " ").replace("\n", " ")
    if len(s) <= limit:
        return s
    return s[: limit - 3] + "..."


def _derive_status(source_text: str, target_text: str) -> str:
    if not source_text and target_text:
        return "missing_source"
    if source_text and not target_text:
        return "missing_target"
    if source_text == target_text:
        return "same"
    return "different"


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="PySide6 staged migration PoC (list -> editor)")
    p.add_argument("--source-mod", required=True, help="source mod directory")
    p.add_argument("--target-mod", required=True, help="target mod directory")
    p.add_argument("--source-lang", default="english")
    p.add_argument("--target-lang", default="japanese")
    p.add_argument("--max-rows", type=int, default=120000)
    p.add_argument("--per-file-limit", type=int, default=5000)
    p.add_argument("--fetch-step", type=int, default=1000)
    return p


def run(argv: Optional[List[str]] = None) -> int:
    try:
        from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt, QSortFilterProxyModel
        from PySide6.QtWidgets import (
            QApplication,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QPlainTextEdit,
            QSplitter,
            QTableView,
            QVBoxLayout,
            QWidget,
        )
    except Exception:
        print("PySide6 is not installed. Run: pip install PySide6")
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

    class CompareTableModel(QAbstractTableModel):
        headers = ["file", "id#idx", "source", "target", "status"]

        def __init__(self, data: List[POCCompareRow], fetch_step: int):
            super().__init__()
            self._rows = data
            self._step = max(100, fetch_step)
            self._visible = min(len(data), self._step)

        def rowCount(self, _parent=QModelIndex()):  # type: ignore[override]
            return self._visible

        def columnCount(self, _parent=QModelIndex()):  # type: ignore[override]
            return 5

        def headerData(self, section, orientation, role=Qt.DisplayRole):  # type: ignore[override]
            if role != Qt.DisplayRole:
                return None
            if orientation == Qt.Horizontal and 0 <= section < len(self.headers):
                return self.headers[section]
            return super().headerData(section, orientation, role)

        def data(self, index, role=Qt.DisplayRole):  # type: ignore[override]
            if not index.isValid() or role != Qt.DisplayRole:
                return None
            r = self._rows[index.row()]
            c = index.column()
            if c == 0:
                return r.file_name
            if c == 1:
                return f"{r.sid}#{r.occurrence}"
            if c == 2:
                return _short_text(r.source_text)
            if c == 3:
                return _short_text(r.target_text)
            return r.status

        def canFetchMore(self, _parent=QModelIndex()):  # type: ignore[override]
            return self._visible < len(self._rows)

        def fetchMore(self, _parent=QModelIndex()):  # type: ignore[override]
            if self._visible >= len(self._rows):
                return
            start = self._visible
            self._visible = min(len(self._rows), self._visible + self._step)
            self.beginInsertRows(QModelIndex(), start, self._visible - 1)
            self.endInsertRows()

        def row_at(self, row: int) -> Optional[POCCompareRow]:
            if row < 0 or row >= self._visible:
                return None
            return self._rows[row]

        def update_target(self, row: int, new_text: str) -> None:
            if row < 0 or row >= len(self._rows):
                return
            self._rows[row].target_text = new_text
            self._rows[row].status = _derive_status(self._rows[row].source_text, new_text)
            i1 = self.index(row, 3)
            i2 = self.index(row, 4)
            self.dataChanged.emit(i1, i2, [Qt.DisplayRole])

    class MultiFieldFilterProxy(QSortFilterProxyModel):
        def __init__(self, parent: QObject | None = None):
            super().__init__(parent)
            self._needle = ""
            self.setFilterCaseSensitivity(Qt.CaseInsensitive)

        def set_needle(self, text: str) -> None:
            self._needle = (text or "").strip().lower()
            self.invalidateFilter()

        def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex):  # type: ignore[override]
            if not self._needle:
                return True
            m = self.sourceModel()
            if m is None:
                return True
            values: List[str] = []
            for c in range(5):
                i = m.index(source_row, c, source_parent)
                values.append(str(m.data(i, Qt.DisplayRole) or "").lower())
            return any(self._needle in v for v in values)

    class MainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("PySide6 staged migration PoC")
            self.resize(1600, 900)
            self.model = CompareTableModel(rows, fetch_step=args.fetch_step)
            self.proxy = MultiFieldFilterProxy(self)
            self.proxy.setSourceModel(self.model)
            self.current_source_row = -1

            central = QWidget(self)
            root = QVBoxLayout(central)
            top = QHBoxLayout()
            top.addWidget(QLabel("filter"))
            self.filter_edit = QLineEdit()
            top.addWidget(self.filter_edit, 1)
            self.info = QLabel(f"rows={len(rows)}")
            top.addWidget(self.info)
            root.addLayout(top)

            splitter = QSplitter(Qt.Horizontal)
            self.table = QTableView()
            self.table.setModel(self.proxy)
            self.table.setSortingEnabled(False)
            self.table.setAlternatingRowColors(True)
            self.table.verticalHeader().setVisible(False)
            self.table.setSelectionBehavior(QTableView.SelectRows)
            self.table.setSelectionMode(QTableView.SingleSelection)
            splitter.addWidget(self.table)

            editor = QWidget()
            editor_l = QVBoxLayout(editor)
            editor_l.addWidget(QLabel("source"))
            self.source_text = QPlainTextEdit()
            self.source_text.setReadOnly(True)
            editor_l.addWidget(self.source_text, 1)
            editor_l.addWidget(QLabel("target"))
            self.target_text = QPlainTextEdit()
            editor_l.addWidget(self.target_text, 1)
            self.apply_btn = QPushButton("Apply to selected row")
            editor_l.addWidget(self.apply_btn)
            splitter.addWidget(editor)
            splitter.setSizes([1000, 600])
            root.addWidget(splitter, 1)

            self.setCentralWidget(central)
            self.filter_edit.textChanged.connect(self.on_filter_changed)
            self.table.selectionModel().selectionChanged.connect(self.on_selection_changed)
            self.apply_btn.clicked.connect(self.on_apply_clicked)

        def on_filter_changed(self, text: str) -> None:
            self.proxy.set_needle(text)

        def on_selection_changed(self, *_args) -> None:
            idxs = self.table.selectionModel().selectedRows()
            if not idxs:
                self.current_source_row = -1
                self.source_text.setPlainText("")
                self.target_text.setPlainText("")
                return
            proxy_idx = idxs[0]
            src_idx = self.proxy.mapToSource(proxy_idx)
            r = self.model.row_at(src_idx.row())
            if r is None:
                return
            self.current_source_row = src_idx.row()
            self.source_text.setPlainText(r.source_text)
            self.target_text.setPlainText(r.target_text)

        def on_apply_clicked(self) -> None:
            if self.current_source_row < 0:
                QMessageBox.information(self, "Info", "No row selected.")
                return
            self.model.update_target(self.current_source_row, self.target_text.toPlainText())

    app = QApplication(sys.argv[:1])
    mw = MainWindow()
    mw.show()
    app.exec()
    return 0


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))

