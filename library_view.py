import textwrap
from pathlib import Path

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QListView, QListWidget,
    QListWidgetItem, QMenu, QPushButton, QVBoxLayout, QWidget,
)

ICON = QSize(120, 170)
GRID = QSize(152, 252)  # one full cell; spacing is 0 so this is the exact column width


class CenteredGrid(QListWidget):
    """An icon grid whose columns stay centred in the window at any width."""

    def __init__(self):
        super().__init__()
        self._margin = None
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self.recenter())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.recenter()

    def recenter(self):
        cell = self.gridSize().width()
        if cell <= 0:
            return
        bar = self.verticalScrollBar()
        shown = bar.isVisible()
        bar_w = bar.sizeHint().width()
        full = self.width() - (bar_w if shown else 0)
        # Qt wraps as if the scrollbar is always there, so keep room for it when it is hidden
        extra = 4 + (0 if shown else bar_w)
        columns = max(1, (full - 2 * extra) // cell)
        left = max(0, (full - columns * cell) // 2)
        right = max(0, left - extra)
        if (left, right) != self._margin:
            self._margin = (left, right)
            self.setViewportMargins(left, 0, right, 0)
            self.doItemsLayout()


class LibraryView(QWidget):
    book_chosen = Signal(str)  # path of the book to open

    def __init__(self, library):
        super().__init__()
        self.library = library

        title = QLabel("Library")
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        add = QPushButton("Add books…")
        add.clicked.connect(self.add_books)
        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch()
        header.addWidget(add)

        self.grid = CenteredGrid()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(ICON)
        self.grid.setGridSize(GRID)
        self.grid.setResizeMode(QListView.Adjust)  # re-wraps the covers when the window resizes
        self.grid.setMovement(QListView.Static)
        self.grid.setWordWrap(True)
        self.grid.setSpacing(0)
        self.grid.setUniformItemSizes(True)
        self.grid.setFrameShape(QListWidget.NoFrame)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._menu)
        self.grid.itemClicked.connect(self._clicked)

        self.empty = QLabel("Your library is empty.\nAdd a PDF or EPUB to begin.", alignment=Qt.AlignCenter)
        self.empty.setStyleSheet("color: #888;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addLayout(header)
        layout.addWidget(self.grid, stretch=1)
        layout.addWidget(self.empty, stretch=1)

    def refresh(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)  # first-time covers take a moment to make
        try:
            for path, _info in self.library.books():
                self.library.ensure_details(path)
            books = self.library.books()  # read again: titles may have just been filled in
            self.grid.clear()
            for path, info in books:
                self._add_item(path, info)
        finally:
            QApplication.restoreOverrideCursor()
        self.grid.recenter()
        self.grid.setVisible(bool(books))
        self.empty.setVisible(not books)

    def _add_item(self, path: str, info: dict):
        title = info.get("title") or Path(path).stem
        exists = Path(path).exists()
        percent = int(round(info.get("progress", 0) * 100))
        status = "File not found" if not exists else (f"{percent}% read" if percent else "Not started")
        short = textwrap.shorten(title, width=44, placeholder="…")

        item = QListWidgetItem(QIcon(self.library.cover_pixmap(info)), f"{short}\n{status}")
        item.setData(Qt.UserRole, path)
        item.setToolTip(f"{title}\n{path}")
        item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
        if not exists:
            item.setFlags(Qt.NoItemFlags)  # greyed out and unclickable until the file is back
        self.grid.addItem(item)

    def _clicked(self, item):
        self.book_chosen.emit(item.data(Qt.UserRole))

    def add_books(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add books", str(Path.home()), "Books (*.pdf *.epub)"
        )
        for path in paths:
            self.library.add(path)
        if paths:
            self.refresh()

    def _menu(self, pos):
        item = self.grid.itemAt(pos)
        if item is None:
            return
        menu = QMenu(self)
        remove = menu.addAction("Remove from library")
        if menu.exec(self.grid.mapToGlobal(pos)) is remove:
            self.library.remove(item.data(Qt.UserRole))
            self.refresh()