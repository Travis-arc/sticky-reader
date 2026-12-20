from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractSpinBox, QCheckBox, QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QLabel,
    QPushButton, QRadioButton, QSpinBox, QVBoxLayout,
)

from glass import enable_glass
from icons import icon_button
from turn_options import ANIMATIONS, LABELS


class SettingsDialog(QDialog):
    def __init__(self, parent, base, low, high, streak, next_minutes, data_folder, turn_state,
                 crash_reports=False):
        super().__init__(parent)
        enable_glass(self)
        self.setWindowTitle("Settings")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)  # otherwise it can open behind our always-on-top window
        self.setMinimumWidth(420)
        self.wants_open = False  # no longer used; kept so older code that reads it doesn't break

        layout = QVBoxLayout(self)

        # --- session length ---
        self.spin = QSpinBox()
        self.spin.setRange(low, high)
        self.spin.setSingleStep(5)
        self.spin.setSuffix(" min")
        self.spin.setValue(base)
        self.spin.setButtonSymbols(QAbstractSpinBox.NoButtons)  # the − / + buttons beside it replace the built-in arrows
        self.spin.setAlignment(Qt.AlignCenter)
        self.spin.setFixedWidth(110)

        length_row = QHBoxLayout()
        length_row.addWidget(QLabel("Session length"))
        length_row.addStretch()
        length_row.addWidget(icon_button("minus", "Shorter (5 min)", lambda: self.spin.stepBy(-1)))
        length_row.addWidget(self.spin)
        length_row.addWidget(icon_button("plus", "Longer (5 min)", lambda: self.spin.stepBy(1)))
        layout.addLayout(length_row)

        note = QLabel(
            "This is your base length. It applies from your next session; the session you're in keeps "
            "its current length. Every 5 days of reading streak adds 5 minutes on top, up to 180, and "
            "changing the length here restarts those step-ups from the new value."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #888;")
        layout.addWidget(note)

        days = f"{streak} day{'s' if streak != 1 else ''}"
        status = QLabel(f"Current streak: {days}. Your next session at the current setting: {next_minutes} min.")
        status.setWordWrap(True)
        layout.addWidget(status)

        # --- page turning ---
        turning = QGroupBox("Page turning")
        box = QVBoxLayout(turning)
        box.addWidget(QLabel("How a page turns"))
        self.animation_buttons = {}
        for key, label in ANIMATIONS.items():
            radio = QRadioButton(label)  # radios sharing one parent are mutually exclusive
            radio.setChecked(turn_state.get("animation") == key)
            self.animation_buttons[key] = radio
            box.addWidget(radio)
        box.addSpacing(6)
        box.addWidget(QLabel("Ways to turn"))
        self.way_boxes = {}
        for key, label in LABELS.items():
            check = QCheckBox(label)
            check.setChecked(bool(turn_state.get(key, True)))
            self.way_boxes[key] = check
            box.addWidget(check)
        layout.addWidget(turning)

        # --- privacy ---
        privacy = QGroupBox("Privacy")
        privacy_box = QVBoxLayout(privacy)
        self.crash_check = QCheckBox("Send anonymous crash reports")
        self.crash_check.setChecked(bool(crash_reports))
        privacy_box.addWidget(self.crash_check)
        crash_note = QLabel(
            "If the app crashes, it sends the error details, the app version and your Windows "
            "version. Your books, reading history and name are never sent."
        )
        crash_note.setWordWrap(True)
        crash_note.setStyleSheet("color: #888;")
        privacy_box.addWidget(crash_note)
        layout.addWidget(privacy)

        # --- data ---
        folder_button = QPushButton("Open data folder")
        folder_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(data_folder)))
        layout.addWidget(folder_button, alignment=Qt.AlignLeft)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def minutes(self) -> int:
        return self.spin.value()

    def crash_reports(self) -> bool:
        return self.crash_check.isChecked()

    def turn_choices(self) -> dict:
        choices = {key: check.isChecked() for key, check in self.way_boxes.items()}
        choices["animation"] = next(
            (key for key, radio in self.animation_buttons.items() if radio.isChecked()), "flip"
        )
        return choices