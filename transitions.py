import math

from PySide6.QtCore import Qt, QObject, QPointF, QRectF, QEasingCurve, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPolygonF
from PySide6.QtWidgets import QWidget

DURATION_MS = {"flip": 320, "slide": 240}


def _draw_strips(painter, pixmap, w, h, cos_a, squeeze):
    """Draw a page squeezed toward its left edge, like a page seen mid-turn."""
    scale = pixmap.devicePixelRatio()
    x = 0
    while x < w:
        x1 = min(w, x + 3)
        inset = squeeze * (x / w)  # the free edge looks slightly farther away
        source = QRectF(x * scale, 0, (x1 - x) * scale, pixmap.height())
        target = QRectF(x * cos_a, inset, (x1 - x) * cos_a + 1, h - 2 * inset)
        painter.drawPixmap(target, pixmap, source)
        x = x1


def paint_transition(painter: QPainter, size, old, new, direction: int, t: float, kind: str):
    """Draw one frame. direction: +1 next page, -1 previous. t runs 0 -> 1."""
    w, h = size.width(), size.height()
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

    if kind == "slide":
        offset = w * t
        if direction > 0:
            painter.drawPixmap(QPointF(-offset, 0), old)
            painter.drawPixmap(QPointF(w - offset, 0), new)
        else:
            painter.drawPixmap(QPointF(offset, 0), old)
            painter.drawPixmap(QPointF(offset - w, 0), new)
        return

    # Book flip: the turning page swings about the left edge (the spine)
    if direction > 0:
        base, turning, progress = new, old, t       # old page lifts away, revealing the new one
    else:
        base, turning, progress = old, new, 1 - t   # previous page swings back down over this one
    painter.drawPixmap(0, 0, base)

    angle = progress * math.pi / 2
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    edge_x = w * cos_a
    squeeze = h * 0.05 * sin_a

    # shadow thrown onto the page underneath, beside the free edge
    shadow = QLinearGradient(edge_x, 0, edge_x + 36, 0)
    shadow.setColorAt(0, QColor(0, 0, 0, int(90 * sin_a)))
    shadow.setColorAt(1, QColor(0, 0, 0, 0))
    painter.fillRect(QRectF(edge_x, 0, 36, h), shadow)

    painter.setRenderHint(QPainter.Antialiasing, False)
    _draw_strips(painter, turning, w, h, cos_a, squeeze)

    # the turning page darkens as it tips away from the light
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(0, 0, 0, int(80 * sin_a)))
    painter.drawPolygon(QPolygonF([
        QPointF(0, 0), QPointF(edge_x, squeeze), QPointF(edge_x, h - squeeze), QPointF(0, h),
    ]))


class Animator(QObject):
    """Runs a 0 -> 1 animation and reports eased progress."""

    def __init__(self, on_frame, on_done):
        super().__init__()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(lambda value: on_frame(float(value)))
        self.anim.finished.connect(on_done)

    def start(self, kind: str):
        self.anim.stop()
        self.anim.setDuration(DURATION_MS.get(kind, 250))
        self.anim.start()

    def stop(self):
        self.anim.stop()


class TransitionOverlay(QWidget):
    """Sits on top of a widget we can't repaint ourselves (the PDF view) and plays the turn."""

    def __init__(self, parent):
        super().__init__(parent)
        self.old = None
        self.new = None
        self.direction = 1
        self.kind = "flip"
        self.t = 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def start(self, old, rect):
        self.setGeometry(rect)
        self.old, self.new, self.t = old, None, 0.0
        self.show()
        self.raise_()

    def play(self, new, direction: int, kind: str):
        self.new, self.direction, self.kind, self.t = new, direction, kind, 0.0
        self.update()

    def set_progress(self, t: float):
        self.t = t
        self.update()

    def finish(self):
        self.hide()
        self.old = self.new = None

    def paintEvent(self, event):
        if self.old is None:
            return
        painter = QPainter(self)
        if self.new is None:
            painter.drawPixmap(0, 0, self.old)
        else:
            paint_transition(painter, self.size(), self.old, self.new, self.direction, self.t, self.kind)