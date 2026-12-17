import time

from PySide6.QtCore import Qt, QEvent, QPointF, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPalette, QShortcut
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QStackedWidget, QSizePolicy,
)
from contents_dialog import choose_pdf_page

from transitions import Animator, TransitionOverlay
from icons import icon_button

ZOOM_STEP = 1.15
WHEEL_COOLDOWN = 0.35  # seconds between wheel flips, so one trackpad swipe turns one page


class PdfReader(QWidget):
    progress = Signal(str, int)  # book path, page index (0-based)
    open_requested = Signal()
    page_turned = Signal()  # the user turned a page (jumps from the contents don't count)

    def __init__(self, turn):
        super().__init__()
        self.turn = turn
        self.path = None
        self._zoom = 1.0
        self._wheel_budget = 0
        self._last_wheel = 0.0
        self._busy = False  # a page-turn animation is in progress
        self._token = 0     # lets a stale timer recognise it has been superseded

        self.doc = QPdfDocument(self)
        self.view = QPdfView(self)
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.SinglePage)  # one page at a time: flipping, not scrolling
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)   # the whole page is visible
        self.view.viewport().installEventFilter(self)        # lets us flip on wheel and edge clicks
        self.nav = self.view.pageNavigator()
        self.nav.currentPageChanged.connect(self._page_changed)
        self._tint_backdrop()
        self.turn.changed.connect(lambda key: self._tint_backdrop() if key == "theme" else None)

        # Empty state, shown until a book is open
        placeholder = QWidget()
        pl = QVBoxLayout(placeholder)
        self.message = QLabel("Open a book to start reading.", alignment=Qt.AlignCenter)
        self.message.setWordWrap(True)
        open_big = QPushButton("Go to library")
        open_big.clicked.connect(lambda: self.open_requested.emit())
        pl.addStretch()
        pl.addWidget(self.message)
        pl.addWidget(open_big, alignment=Qt.AlignCenter)
        pl.addStretch()

        self.stack = QStackedWidget()
        self.stack.addWidget(placeholder)  # index 0
        self.stack.addWidget(self.view)    # index 1

        # The page-turn animation plays on this overlay, on top of the PDF view
        self.overlay = TransitionOverlay(self.stack)
        self.animator = Animator(self.overlay.set_progress, self._overlay_done)

        # Toolbar
        self.page_label = QLabel("", alignment=Qt.AlignCenter)
        self.page_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # the label yields space, never the buttons
        self.page_label.setStyleSheet("color: #888; font-size: 11px;")
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 2)
        bar.setSpacing(2)
        bar.addWidget(icon_button("back", "Back to your library", lambda: self.open_requested.emit()))
        bar.addWidget(icon_button("contents", "Contents and go to page", self.show_contents))
        bar.addSpacing(4)
        bar.addWidget(icon_button("prev", "Previous page", self.prev_page))
        bar.addWidget(self.page_label, stretch=1)
        bar.addWidget(icon_button("next", "Next page", self.next_page))
        bar.addSpacing(4)
        bar.addWidget(icon_button("minus", "Zoom out", self.zoom_out))
        bar.addWidget(icon_button("plus", "Zoom in", self.zoom_in))
        bar.addWidget(icon_button("fit", "Fit the whole page in the window", self.fit_page))
        bar.addWidget(self.turn.theme_button())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(bar)
        content = QHBoxLayout()
        content.setContentsMargins(10, 0, 10, 8)  # a little glass around the page
        content.addWidget(self.stack)
        layout.addLayout(content, stretch=1)

        for key, step in (
            (Qt.Key_Left, -1), (Qt.Key_PageUp, -1), (Qt.Key_Right, 1), (Qt.Key_PageDown, 1),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda s=step: self._key_turn(s))

    def _tint_backdrop(self):
        """Colour the area around the PDF page to match the theme; the page itself stays as authored."""
        palette = self.view.palette()
        palette.setColor(QPalette.Dark, QColor(self.turn.colors()[0]))
        self.view.setPalette(palette)
    
    def _tool(self, text, slot, tip):
        button = QPushButton(text)
        button.setToolTip(tip)
        button.setFlat(True)
        button.setStyleSheet("padding: 4px 6px;")
        button.clicked.connect(slot)
        return button

    # ----- opening -----

    def open_book(self, path: str, position: int = 0) -> bool:
        self.path = None  # so page signals during loading aren't saved against the wrong book
        self._end_overlay()
        error = self.doc.load(path)
        if error != QPdfDocument.Error.None_:
            self.message.setText(f"Couldn't open that file ({error.name}). Try another PDF.")
            self.stack.setCurrentIndex(0)
            self.page_label.setText("")
            return False

        self.path = path
        self.stack.setCurrentIndex(1)
        self.fit_page()
        page = max(0, min(position, self.doc.pageCount() - 1))
        self.nav.jump(page, QPointF(0, 0))
        self._update_label()
        self.progress.emit(path, page)
        self.view.setFocus()
        return True

    # ----- turning pages -----

    def show_contents(self):
        if not self.path:
            return
        page = choose_pdf_page(self, self.doc, self.nav.currentPage())
        if page is not None:
            self._end_overlay()
            self.nav.jump(max(0, min(page, self.doc.pageCount() - 1)), QPointF(0, 0))
    
    def next_page(self):
        self._go(self.nav.currentPage() + 1)

    def prev_page(self):
        self._go(self.nav.currentPage() - 1)

    def _go(self, page: int):
        if not self.path or not (0 <= page < self.doc.pageCount()):
            return
        current = self.nav.currentPage()
        if page == current:
            return
        kind = self.turn["animation"]

        if self._busy:  # turning again mid-animation: skip the show and just go
            self._end_overlay()
            self.nav.jump(page, QPointF(0, 0))
            return
        if kind == "none" or not self.isVisible():
            self.nav.jump(page, QPointF(0, 0))
            return
            self.page_turned.emit()

        direction = 1 if page > current else -1
        self._busy = True
        self._token += 1
        token = self._token
        self.overlay.start(self.view.grab(), self.stack.rect())  # cover the view with the old page
        self.nav.jump(page, QPointF(0, 0))
        # give the viewer a moment to draw the new page, then animate between the two
        QTimer.singleShot(90, lambda: self._begin_overlay(token, direction, kind))

    def _begin_overlay(self, token: int, direction: int, kind: str):
        if token != self._token or not self._busy:
            return
        self.overlay.play(self.view.grab(), direction, kind)
        self.animator.start(kind)

    def _overlay_done(self):
        self._busy = False
        self.overlay.finish()

    def _end_overlay(self):
        self.animator.stop()
        self._token += 1
        self._overlay_done()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._end_overlay()

    def _key_turn(self, step: int):
        if self.turn["keys"]:
            self._go(self.nav.currentPage() + step)

    def eventFilter(self, obj, event):
        if obj is self.view.viewport() and self.path:
            kind = event.type()
            if kind == QEvent.Wheel and self.turn["wheel"]:
                self._wheel_budget += event.angleDelta().y()
                if abs(self._wheel_budget) >= 120:
                    now = time.monotonic()
                    if now - self._last_wheel > WHEEL_COOLDOWN:
                        self._go(self.nav.currentPage() + (-1 if self._wheel_budget > 0 else 1))
                        self._last_wheel = now
                    self._wheel_budget = 0
                return True  # we handled it; don't also scroll
            if kind == QEvent.MouseButtonRelease and self.turn["click"]:
                x = event.position().x()
                width = self.view.viewport().width()
                if x < width * 0.3:
                    self.prev_page()
                elif x > width * 0.7:
                    self.next_page()
        return super().eventFilter(obj, event)

    def _page_changed(self, page: int):
        self._update_label()
        if self.path:
            self.progress.emit(self.path, page)

    def _update_label(self):
        if self.path:
            self.page_label.setText(f"{self.nav.currentPage() + 1} / {self.doc.pageCount()}")

    # ----- zoom -----

    def zoom_in(self):
        self._set_zoom(self._zoom * ZOOM_STEP)

    def zoom_out(self):
        self._set_zoom(self._zoom / ZOOM_STEP)

    def _set_zoom(self, zoom: float):
        self._zoom = max(0.3, min(zoom, 4.0))
        self.view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.view.setZoomFactor(self._zoom)

    def fit_page(self):
        self._zoom = 1.0
        self.view.setZoomMode(QPdfView.ZoomMode.FitInView)