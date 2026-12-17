import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap,
)
from PySide6.QtWidgets import QApplication, QToolButton, QWidget
from glass import text_color

HOVER_STYLE = (
    "QToolButton { border: none; border-radius: 8px; background: transparent; }"
    "QToolButton:hover { background: rgba(128, 128, 128, 55); }"
    "QToolButton:pressed { background: rgba(128, 128, 128, 90); }"
)


def _ink() -> QColor:
    """Icon colour: the same light or dark text colour the glass theme uses, slightly softened."""
    color = QColor(text_color())
    color.setAlphaF(0.88)
    return color


def _poly(painter: QPainter, points: list):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    painter.drawPath(path)


def _draw(name: str, p: QPainter, color: QColor):
    """Line icons on a 24 x 24 grid."""
    p.setPen(QPen(color, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)

    if name == "back":  # arrow pointing left
        p.drawLine(QPointF(19, 12), QPointF(5, 12))
        _poly(p, [(11, 6), (5, 12), (11, 18)])
    elif name == "prev":
        _poly(p, [(15, 5), (8, 12), (15, 19)])
    elif name == "next":
        _poly(p, [(9, 5), (16, 12), (9, 19)])
    elif name == "contents":  # a list
        for y in (7, 12, 17):
            p.drawLine(QPointF(9, y), QPointF(20, y))
        p.setPen(QPen(color, 2.6, Qt.SolidLine, Qt.RoundCap))
        for y in (7, 12, 17):
            p.drawPoint(QPointF(4.5, y))
    elif name == "minus":
        p.drawLine(QPointF(6, 12), QPointF(18, 12))
    elif name == "plus":
        p.drawLine(QPointF(6, 12), QPointF(18, 12))
        p.drawLine(QPointF(12, 6), QPointF(12, 18))
    elif name == "fit":  # four corner brackets
        _poly(p, [(4, 9), (4, 4), (9, 4)])
        _poly(p, [(15, 4), (20, 4), (20, 9)])
        _poly(p, [(20, 15), (20, 20), (15, 20)])
        _poly(p, [(9, 20), (4, 20), (4, 15)])
    elif name == "theme":  # a circle, half filled
        circle = QPainterPath()
        circle.addEllipse(QPointF(12, 12), 8, 8)
        left = QPainterPath()
        left.addRect(QRectF(0, 0, 12, 24))
        p.fillPath(circle.intersected(left), color)
        p.drawEllipse(QPointF(12, 12), 8, 8)
    elif name == "settings":  # a cog
        p.drawEllipse(QPointF(12, 12), 6.2, 6.2)
        p.drawEllipse(QPointF(12, 12), 2.4, 2.4)
        for k in range(8):
            angle = k * math.pi / 4
            c, s = math.cos(angle), math.sin(angle)
            p.drawLine(QPointF(12 + 6.9 * c, 12 + 6.9 * s), QPointF(12 + 9.6 * c, 12 + 9.6 * s))


def icon(name: str) -> QIcon:
    size = 96  # drawn large, then scaled down by Qt, so it stays sharp on high-DPI screens
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.scale(size / 24, size / 24)
    _draw(name, painter, _ink())
    painter.end()
    return QIcon(pixmap)


def icon_button(name: str, tip: str, slot, size: int = 32) -> QToolButton:
    button = QToolButton()
    button.setIcon(icon(name))
    button.setIconSize(QSize(20, 20))
    button.setFixedSize(size, size)
    button.setToolTip(tip)
    button.setAutoRaise(True)
    button.setCursor(Qt.PointingHandCursor)
    button.setStyleSheet(HOVER_STYLE)
    button.clicked.connect(slot)
    return button


def text_button(text: str, tip: str, slot) -> QToolButton:
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setFixedSize(32, 32)
    button.setAutoRaise(True)
    button.setCursor(Qt.PointingHandCursor)
    button.setStyleSheet(HOVER_STYLE + "QToolButton { font-size: 12px; font-weight: 600; }")
    button.clicked.connect(slot)
    return button


def _flame_paths():
    """The flame outline and its inner glow, in a 20 x 26 box."""
    outer = QPainterPath(QPointF(10, 0))
    outer.cubicTo(QPointF(12, 6), QPointF(19, 9), QPointF(19, 17))
    outer.cubicTo(QPointF(19, 22.5), QPointF(15, 26), QPointF(10, 26))
    outer.cubicTo(QPointF(5, 26), QPointF(1, 22.5), QPointF(1, 17))
    outer.cubicTo(QPointF(1, 13), QPointF(3.5, 10.5), QPointF(5.5, 8.5))
    outer.cubicTo(QPointF(5.5, 11), QPointF(7, 12.5), QPointF(8, 12.5))
    outer.cubicTo(QPointF(7, 8), QPointF(8.5, 3), QPointF(10, 0))
    outer.closeSubpath()

    inner = QPainterPath(QPointF(10, 12.5))
    inner.cubicTo(QPointF(11.5, 15), QPointF(14.5, 16.5), QPointF(14.5, 20.5))
    inner.cubicTo(QPointF(14.5, 23.5), QPointF(12.5, 25), QPointF(10, 25))
    inner.cubicTo(QPointF(7.5, 25), QPointF(5.5, 23.5), QPointF(5.5, 20.5))
    inner.cubicTo(QPointF(5.5, 17.5), QPointF(8.5, 16.5), QPointF(10, 12.5))
    inner.closeSubpath()
    return outer, inner


class StreakBadge(QWidget):
    """A flame with the streak count underneath. Orange once today's session is done, grey until then."""

    def __init__(self):
        super().__init__()
        self.count = 0
        self.lit = False
        self.setFixedSize(40, 52)

    def set_streak(self, count: int, lit: bool):
        self.count, self.lit = count, lit
        self.setToolTip(f"{count}-day streak" if count else "No streak yet: finish a session to start one")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        outer, inner = _flame_paths()

        p.save()
        p.translate((self.width() - 20) / 2, 3)
        gradient = QLinearGradient(10, 0, 10, 26)
        if self.lit:
            gradient.setColorAt(0, QColor("#ffb02e"))
            gradient.setColorAt(1, QColor("#ff4d1a"))
            glow = QColor("#ffe27a")
        else:
            gradient.setColorAt(0, QColor("#8a8f98"))
            gradient.setColorAt(1, QColor("#666a72"))
            glow = QColor("#a9adb4")
        p.setPen(Qt.NoPen)
        p.setBrush(gradient)
        p.drawPath(outer)
        p.setBrush(glow)
        p.drawPath(inner)
        p.restore()

        font = p.font()
        font.setPixelSize(13)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ff9a3c") if self.lit else QColor("#8a8f98"))
        p.drawText(QRectF(0, 32, self.width(), 18), Qt.AlignHCenter | Qt.AlignTop, str(self.count))