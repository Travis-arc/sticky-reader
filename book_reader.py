from pathlib import Path

from PySide6.QtWidgets import QWidget, QVBoxLayout, QStackedWidget

from turn_options import TurnOptions
from pdf_reader import PdfReader
from epub_reader import EpubReader, POSITION_SCALE
from library_data import Library
from library_view import LibraryView
from PySide6.QtCore import Signal


class BookReader(QWidget):
    """Holds the library and both readers, and decides which one you're looking at."""
    page_turned = Signal()  # forwarded from whichever reader is in use

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.library = Library(store)
        self.turn = TurnOptions(store.settings().get("page_turn", {}), self._save_turn)

        self.pdf = PdfReader(self.turn)
        self.epub = EpubReader(self.turn)
        self.shelf = LibraryView(self.library)
        self.shelf.book_chosen.connect(self.open_path)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.pdf)
        self.stack.addWidget(self.epub)
        self.stack.addWidget(self.shelf)

        for reader in (self.pdf, self.epub):
            reader.progress.connect(self._on_progress)
            reader.open_requested.connect(self.show_library)  # the readers' "Library" button
        for reader in (self.pdf, self.epub):
            reader.progress.connect(self._on_progress)
            reader.open_requested.connect(self.show_library)  # the readers' "Library" button
            reader.page_turned.connect(self.page_turned)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

    def _save_turn(self, state: dict):
        settings = self.store.settings()
        settings["page_turn"] = dict(state)
        self.store.save_settings(settings)

    def start(self):
        """On launch: pick up the book you were reading, or show the library."""
        path = self.library.last_book()
        if path and Path(path).exists() and self.open_path(path):
            return
        self.show_library()

    def show_library(self):
        self.shelf.refresh()
        self.stack.setCurrentWidget(self.shelf)

    def open_path(self, path: str) -> bool:
        reader = self.epub if Path(path).suffix.lower() == ".epub" else self.pdf
        self.library.add(path)  # does nothing if it's already on the shelf
        ok = reader.open_book(path, self.library.position(path))  # back to where you left off
        if ok:
            self.library.opened(path)
        self.stack.setCurrentWidget(reader)  # on failure this shows that reader's error message
        return ok

    def _on_progress(self, path: str, position: int):
        if path.lower().endswith(".epub"):
            chapter, within = divmod(position, POSITION_SCALE)
            fraction = (chapter + within / POSITION_SCALE) / max(1, len(self.epub.chapters))
        else:
            fraction = position / max(1, self.pdf.doc.pageCount() - 1)
        self.library.update_progress(path, position, min(1.0, fraction))