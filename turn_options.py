from PySide6.QtCore import QObject, QSize, Signal
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QToolButton
from icons import icon

DEFAULTS = {
    "keys": True, "click": True, "wheel": True,
    "animation": "flip", "font_offset": 0, "theme": "light",
}
ANIMATIONS = {"flip": "Book flip", "slide": "Slide", "none": "No animation"}
THEMES = {  # key: (menu label, page colour, text colour)
    "light": ("Light", "#fbfaf7", "#222222"),
    "sepia": ("Sepia", "#f4ecd8", "#4a3b28"),
    "dark": ("Dark", "#1e1f22", "#d4d4d4"),
}
LABELS = {
    "keys": "Keyboard: ← → and Page Up / Down",
    "click": "Click the left or right edge of the page",
    "wheel": "Mouse wheel or trackpad swipe",
}


class TurnOptions(QObject):
    """Reader options shared by both readers: how pages turn, which inputs turn them, text size, theme."""

    changed = Signal(str)  # the key that just changed

    def __init__(self, saved: dict, on_change):
        super().__init__()
        self.state = {**DEFAULTS, **saved}
        self.on_change = on_change

        # Turn menu
        self.menu = QMenu()
        self._header(self.menu, "How a page turns")
        group = QActionGroup(self.menu)
        group.setExclusive(True)
        for key, label in ANIMATIONS.items():
            action = self.menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.state["animation"] == key)
            group.addAction(action)
            action.triggered.connect(lambda _checked=False, k=key: self._set("animation", k))

        self.menu.addSeparator()
        self._header(self.menu, "Ways to turn")
        for key, label in LABELS.items():
            action = self.menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(bool(self.state[key]))
            action.toggled.connect(lambda checked, k=key: self._set(k, checked))

        # Theme menu
        self.theme_menu = QMenu()
        theme_group = QActionGroup(self.theme_menu)
        theme_group.setExclusive(True)
        for key, (label, _paper, _ink) in THEMES.items():
            action = self.theme_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.state["theme"] == key)
            theme_group.addAction(action)
            action.triggered.connect(lambda _checked=False, k=key: self._set("theme", k))

    @staticmethod
    def _header(menu: QMenu, text: str):
        action = menu.addAction(text)
        action.setEnabled(False)

    def _set(self, key, value):
        self.state[key] = value
        self.on_change(self.state)
        self.changed.emit(key)

    def set(self, key, value):
        self._set(key, value)

    def __getitem__(self, key):
        return self.state[key]

    def colors(self):
        """(page colour, text colour) for the current theme."""
        _label, paper, ink = THEMES.get(self.state["theme"], THEMES["light"])
        return paper, ink

    def _make_button(self, text: str, tip: str, menu: QMenu) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setMenu(menu)
        button.setStyleSheet(
            "QToolButton { padding: 4px 6px; border: none; }"
            "QToolButton::menu-indicator { image: none; }"
        )
        return button

    def button(self) -> QToolButton:
        return self._make_button("Turn ▾", "Choose how pages turn", self.menu)

    def theme_button(self) -> QToolButton:
        button = self._make_button("", "Reading theme", self.theme_menu)
        button.setIcon(icon("theme"))
        button.setIconSize(QSize(20, 20))
        button.setFixedSize(32, 32)
        button.setStyleSheet(
            "QToolButton { border: none; border-radius: 8px; }"
            "QToolButton:hover { background: rgba(128, 128, 128, 55); }"
            "QToolButton::menu-indicator { image: none; }"
        )
        return button