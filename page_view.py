import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSizeF, QSize, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QAbstractTextDocumentLayout, QColor, QFont, QImage, QPainter, QPalette, QPixmap, QTextDocument, QPainterPath,
)
from PySide6.QtWidgets import QWidget

from transitions import Animator, paint_transition


WHEEL_COOLDOWN = 0.35  # seconds between wheel flips, so one trackpad swipe turns one page
TARGET_LINES = 26   # lines a page should hold; raise this for smaller text (e.g. 30), lower it for bigger
TARGET_CHARS = 50   # characters per line to aim for

def book_style(ink: str) -> str:
    return (
        f"body {{ color: {ink}; }} "
        f"a {{ color: {ink}; text-decoration: none; }} "
        "p { margin-top: 0px; margin-bottom: 8px; line-height: 130%; text-align: justify; } "
        "h1, h2, h3 { margin-top: 12px; margin-bottom: 10px; } "
    )


class BookDocument(QTextDocument):
    """A text document that serves the EPUB's images, scaled to fit on one page."""

    def __init__(self, images: dict, max_size: QSize):
        super().__init__()
        self.images = images
        self.max_size = max_size

    def loadResource(self, rtype, url):
        data = self.images.get(Path(url.path()).name)
        if data:
            image = QImage.fromData(data)
            if not image.isNull():
                if image.width() > self.max_size.width() or image.height() > self.max_size.height():
                    image = image.scaled(self.max_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                return image
        return super().loadResource(rtype, url)


class PageView(QWidget):
    layout_changed = Signal()   # current page or page count changed
    clicked_side = Signal(int)  # -1 = left edge clicked, +1 = right edge clicked
    wheeled = Signal(int)       # -1 = wheel up (previous), +1 = wheel down (next)

    def __init__(self, turn):
        super().__init__()
        self.turn = turn
        self.images = {}
        self.html = ""
        self.doc = None
        self.page = 0
        self.font_offset = int(self.turn["font_offset"])  # the user's A- / A+ nudges, remembered
        self._wheel_budget = 0
        self._last_wheel = 0.0
        self.setFocusPolicy(Qt.StrongFocus)

        # page-turn animation state (_t is None when nothing is animating)
        self._old = None
        self._new = None
        self._direction = 1
        self._kind = "flip"
        self._t = None
        self._animator = Animator(self._frame, self._done)

        # Re-flow shortly after the user stops resizing, not on every pixel
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(150)
        self._resize_timer.timeout.connect(self._reflow)
        self.turn.changed.connect(self._option_changed)

    # ----- sizing: everything follows the window -----

    def _margin(self) -> int:
        return max(14, min(36, int(self.width() * 0.055)))

    def _font_pt(self) -> int:
        # Size the text so a page holds about TARGET_LINES lines of TARGET_CHARS characters
        page = self._page_size()
        by_height = page.height() / TARGET_LINES / 1.3 * 0.75     # 1.3 = line height, 0.75 = px to pt
        by_width = page.width() / TARGET_CHARS / 0.5 * 0.75       # 0.5 = average character width in em
        base = max(8, min(by_height, by_width, 22))
        return max(7, min(36, round(base) + self.font_offset))

    def _page_size(self) -> QSizeF:
        m = self._margin()
        return QSizeF(max(50, self.width() - 2 * m), max(50, self.height() - 2 * m))

    # ----- building and layout -----

    def _build(self):
        size = self._page_size()
        doc = BookDocument(self.images, QSize(int(size.width()), int(size.height() * 0.9)))
        font = QFont()
        font.setFamilies(["Georgia", "Cambria", "Times New Roman"])
        font.setPointSize(self._font_pt())
        doc.setDefaultFont(font)
        doc.setDefaultStyleSheet(book_style(self.turn.colors()[1]))
        doc.setDocumentMargin(0)
        doc.setPageSize(size)
        doc.setHtml(self.html)
        self.doc = doc

    def set_html(self, html: str, fraction: float = 0.0, at_end: bool = False, direction: int = 0):
        """Show a chapter. direction +1 / -1 plays a page turn from the previous view."""
        old = self._capture() if direction else None
        self.html = html
        self._build()
        if at_end:
            self.page = self.page_count() - 1
        else:
            self.page = self._page_of(int(fraction * max(1, self.doc.characterCount() - 1)))
        self._changed()
        self._play(old, direction)

    def _reflow(self):
        """Rebuild for the new size or font, landing on the same text as before."""
        if self.doc is None:
            return
        self._cancel_animation()
        position = self._top_position()
        self._build()
        self.page = self._page_of(position)
        self._changed()

    def change_font(self, delta: int):
        self.font_offset = max(-3, min(14, self.font_offset + delta))
        self.turn.set("font_offset", self.font_offset)
        self._reflow()

    def _option_changed(self, key: str):
        if key == "theme":
            self._reflow()  # rebuild with the new text colour, staying on the same passage
            self.update()

    # ----- where we are -----

    def page_count(self) -> int:
        return max(1, self.doc.pageCount()) if self.doc else 0

    def current_page(self) -> int:
        return self.page

    def _top_position(self) -> int:
        y = self.page * self.doc.pageSize().height() + 1
        return self.doc.documentLayout().hitTest(QPointF(0, y), Qt.FuzzyHit)

    def fraction(self) -> float:
        if self.doc is None:
            return 0.0
        return self._top_position() / max(1, self.doc.characterCount() - 1)

    def _page_of(self, position: int) -> int:
        block = self.doc.findBlock(position)
        if not block.isValid():
            return 0
        top = self.doc.documentLayout().blockBoundingRect(block).top()
        line = block.layout().lineForTextPosition(position - block.position())
        y = top + (line.y() if line.isValid() else 0)
        page = int(y // self.doc.pageSize().height())
        return max(0, min(page, self.page_count() - 1))

    def flip(self, direction: int) -> bool:
        """Turn one page. Returns False if we're already at the edge of this chapter."""
        target = self.page + direction
        if self.doc and 0 <= target < self.page_count():
            old = self._capture()
            self.page = target
            self._changed()
            self._play(old, direction)
            return True
        return False

    def _changed(self):
        self.update()
        self.layout_changed.emit()

    # ----- page-turn animation -----

    def _wants_animation(self) -> bool:
        return self.turn["animation"] != "none" and self.doc is not None and self.isVisible()

    def _capture(self):
        """Snapshot of the page as it is now, taken just before it changes."""
        self._cancel_animation()
        return self._snapshot() if self._wants_animation() else None

    def _play(self, old, direction: int):
        if old is None or not direction:
            return
        self._old = old
        self._new = self._snapshot()
        self._direction = direction
        self._kind = self.turn["animation"]
        self._t = 0.0
        self._animator.start(self._kind)

    def _frame(self, t: float):
        self._t = t
        self.update()

    def _done(self):
        self._t = None
        self._old = self._new = None
        self.update()

    def _cancel_animation(self):
        if self._t is not None:
            self._animator.stop()
            self._done()

    def _snapshot(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pixmap = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pixmap.setDevicePixelRatio(dpr)
        painter = QPainter(pixmap)
        self._draw_page(painter)
        painter.end()
        return pixmap

    # ----- painting and input -----

    def _draw_page(self, painter: QPainter):
        painter.fillRect(QRectF(0, 0, self.width(), self.height()), QColor(self.turn.colors()[0]))
        if self.doc is None:
            return
        margin = self._margin()
        size = self.doc.pageSize()
        top = self.page * size.height()
        painter.save()
        painter.translate(margin, margin - top)
        # Set the text colour here; otherwise Windows dark mode makes it white on our light page
        palette = QPalette()
        palette.setColor(QPalette.Text, QColor(self.turn.colors()[1]))
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette = palette
        context.clip = QRectF(0, top, size.width(), size.height())
        painter.setClipRect(context.clip)
        self.doc.documentLayout().draw(painter, context)
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        card = QPainterPath()
        card.addRoundedRect(QRectF(self.rect()), 14, 14)  # a paper card with rounded corners, floating on the glass
        painter.setClipPath(card)
        if self._t is not None and self._old is not None and self._new is not None:
            paint_transition(painter, self.size(), self._old, self._new, self._direction, self._t, self._kind)
        else:
            self._draw_page(painter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._cancel_animation()
        if self.doc is not None:
            self._resize_timer.start()

    def mouseReleaseEvent(self, event):
        x = event.position().x()
        if x < self.width() * 0.3:
            self.clicked_side.emit(-1)
        elif x > self.width() * 0.7:
            self.clicked_side.emit(1)
        self.setFocus()

    def wheelEvent(self, event):
        self._wheel_budget += event.angleDelta().y()
        if abs(self._wheel_budget) >= 120:
            now = time.monotonic()
            if now - self._last_wheel > WHEEL_COOLDOWN:
                self.wheeled.emit(-1 if self._wheel_budget > 0 else 1)
                self._last_wheel = now
            self._wheel_budget = 0
        event.accept()