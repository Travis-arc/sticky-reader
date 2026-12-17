from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget
from glass import enable_glass


class CallPill(QWidget):
    """The small always-on-top bar shown while the reader is hidden in call mode."""

    resume_requested = Signal()

    def __init__(self):
        super().__init__()
        self._drag = None
        enable_glass(self)
        self.setAttribute(Qt.WA_TranslucentBackground, True)  # a frameless window, so it can have genuinely rounded corners
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(
            "#glass { background: #26272b; border: 1px solid rgba(255,255,255,50); border-radius: 12px; }"
            "QLabel { color: #e6e6e6; }"
            "QPushButton { color: #e6e6e6; background: #3a3b40; border: none; padding: 4px 10px; border-radius: 6px; }"
            "QPushButton:hover { background: #4a4b52; }"
        )

        self.label = QLabel("Reading paused")
        button = QPushButton("Back to reading")
        button.clicked.connect(self.resume_requested)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.addWidget(self.label)
        layout.addSpacing(8)
        layout.addWidget(button)

    def set_text(self, text: str):
        self.label.setText(text)

    def show_at_top(self):
        self.adjustSize()
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.top() + 10)
        self.show()
        self.raise_()

    # drag the pill anywhere you like
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, event):
        self._drag = None

    def closeEvent(self, event):
        event.ignore()  # Alt+F4 can't dismiss it; only "Back to reading" does