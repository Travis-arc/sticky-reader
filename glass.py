from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette


def is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # older Qt
        return QGuiApplication.palette().color(QPalette.Window).lightness() < 128


def text_color() -> str:
    return "#f1f1f4" if is_dark() else "#1c1c1e"


def enable_glass(widget):
    """Gives a window or dialog the app's solid background.
    (The name is left over from the glass experiment, so nothing else had to change.)"""
    widget.setObjectName("glass")  # the stylesheet below targets this name
    widget.setAttribute(Qt.WA_StyledBackground, True)


_QSS = Template("""
#glass { background: $bg; color: $text; }
#glass QLabel { background: transparent; }

QGroupBox { background: $soft; border: 1px solid $edge; border-radius: 12px; margin-top: 14px; padding: 12px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }

QPushButton { background: $soft; border: 1px solid $edge; border-radius: 9px; padding: 6px 14px; }
QPushButton:hover { background: $hover; }
QPushButton:disabled { color: $mute; background: transparent; }
QPushButton[flat="true"] { background: transparent; border: none; padding: 4px 8px; }
QPushButton[flat="true"]:hover { background: $soft; }

QSpinBox, QLineEdit { background: $soft; border: 1px solid $edge; border-radius: 8px; padding: 4px 8px; }

QListWidget, QTreeView { background: transparent; border: none; outline: none; }
QListWidget::item { border-radius: 12px; padding: 4px; }
QListWidget::item:hover, QTreeView::item:hover { background: $soft; }
QListWidget::item:selected, QTreeView::item:selected { background: $hover; color: $text; }

QSlider::groove:horizontal { height: 4px; background: $edge; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: $text; }
""")


def stylesheet() -> str:
    """The app-wide look. Call after QApplication exists, then app.setStyleSheet(...)."""
    if is_dark():
        bg = "#1e1f26"
        soft, hover, edge, mute = "rgba(255,255,255,20)", "rgba(255,255,255,38)", "rgba(255,255,255,40)", "rgba(255,255,255,110)"
    else:
        bg = "#f5f5f8"
        soft, hover, edge, mute = "rgba(0,0,0,12)", "rgba(0,0,0,24)", "rgba(0,0,0,28)", "rgba(0,0,0,110)"
    return _QSS.substitute(bg=bg, text=text_color(), soft=soft, hover=hover, edge=edge, mute=mute)