import sys
import json
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QEvent, QPoint, QStandardPaths
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QShortcut, QIcon
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QDialog, QLineEdit, QDialogButtonBox, QInputDialog, QSlider,
)

from book_reader import BookReader
from call_pill import CallPill
from history import completed_days, current_streak, session_minutes
from icons import StreakBadge, icon_button
from settings_dialog import SettingsDialog
from glass import enable_glass, stylesheet
from PySide6.QtWidgets import QMessageBox
from telemetry import start_crash_reports, stop_crash_reports


def setup_crash_reports(store):
    settings = store.settings()
    if "crash_reports" not in settings:  # first launch: ask once
        box = QMessageBox()
        box.setWindowTitle("Help improve Sticky Reader")
        box.setText("Send anonymous crash reports?")
        box.setInformativeText(
            "If the app crashes, it can send the error details, the app version and "
            "your Windows version so I can fix it. Your books, reading history and "
            "name are never sent. You can change this later in Settings."
        )
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        settings["crash_reports"] = box.exec() == QMessageBox.Yes
        store.save_settings(settings)
    if settings.get("crash_reports"):
        start_crash_reports()

def resource_path(name):
    base = getattr(sys, "_MEIPASS", Path(__file__).parent)
    return Path(base) / name

APP_NAME = "StickyReader"
DEFAULT_MINUTES = 45
MIN_MINUTES, MAX_MINUTES = 15, 180
CALL_MODE_SECONDS = 60 * 60  # longest a single call-mode pause can last
MAX_CALL_USES = 2            # call-mode uses allowed per session
DEV_SECONDS = None  # set to 30 to test the lock quickly, then put back to None
EXIT_PHRASE = "I am choosing to stop reading now and I know I can start again whenever I am ready"
def resource_path(name: str) -> Path:
    """Where a bundled file lives: next to main.py when developing, inside the app folder once built."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


# ---------- storage ----------

def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def write_json(path: Path, data) -> None:
    # Write to a temp file, then swap it in, so a crash never leaves a half-written file
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


class Store:
    def __init__(self):
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        folder.mkdir(parents=True, exist_ok=True)
        self.settings_path = folder / "settings.json"
        self.session_path = folder / "session.json"
        self.history_path = folder / "history.jsonl"
        self.library_path = folder / "library.json"

    def settings(self) -> dict:
        return read_json(self.settings_path, {})

    def save_settings(self, settings: dict) -> None:
        write_json(self.settings_path, settings)

    def session(self):
        return read_json(self.session_path, None)

    def save_session(self, session: dict) -> None:
        write_json(self.session_path, session)

    def clear_session(self) -> None:
        self.session_path.unlink(missing_ok=True)

    def library(self) -> dict:
        return read_json(self.library_path, {})

    def save_library(self, library: dict) -> None:
        write_json(self.library_path, library)

    def log(self, entry: dict) -> None:
        with open(self.history_path, "a") as f:
            f.write(json.dumps(entry) + "\n")


def settle_call_mode(store: Store, session: dict) -> dict:
    """If the app was closed during call mode, credit that pause (up to the cap) and carry on."""
    paused_at = session.pop("paused_at", None)
    if paused_at is None:
        return session
    paused = max(0.0, min(time.time() - paused_at, CALL_MODE_SECONDS))
    session["start"] += paused
    store.log({"event": "call_mode", "started": paused_at, "ended": paused_at + paused, "ended_by": "relaunch"})
    store.save_session(session)
    return session


def get_or_start_session(store: Store) -> dict:
    """Resume an unfinished session, or start a new one: the user's length plus any streak step-ups."""
    settings = store.settings()

    if "session_minutes" not in settings:  # first launch: ask once, reuse forever
        minutes, ok = QInputDialog.getInt(
            None, "Welcome",
            "How many minutes should each reading session last?",
            DEFAULT_MINUTES, MIN_MINUTES, MAX_MINUTES, 5,
        )
        settings["session_minutes"] = minutes if ok else DEFAULT_MINUTES
        store.save_settings(settings)

    session = store.session()
    if session:
        session = settle_call_mode(store, session)
        if time.time() - session["start"] < session["length"]:
            return session  # unfinished: resume the countdown
        # It ran out while the app was closed: that's not a finished session, so it doesn't count for the streak
        store.log({**session, "ended": session["start"] + session["length"], "outcome": "lapsed"})
        store.clear_session()

    streak = current_streak(completed_days(store.history_path), date.today())
    offset = settings.get("streak_offset", 0)
    if streak < offset:  # the streak broke since the length was last changed: step-ups start fresh
        offset = settings["streak_offset"] = 0
        store.save_settings(settings)
    minutes = session_minutes(settings["session_minutes"], streak, offset)
    session = {"start": time.time(), "length": DEV_SECONDS or minutes * 60, "streak": streak}
    store.save_session(session)
    return session


# ---------- emergency exit ----------

class PasteBlockedLineEdit(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.setAcceptDrops(False)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            return  # swallow Ctrl+V / Cmd+V / Shift+Insert
        super().keyPressEvent(event)


class ExitDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        enable_glass(self)
        self.setWindowTitle("Leave early?")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("To end this session early, type this exactly:"))

        phrase = QLabel(EXIT_PHRASE)
        phrase.setWordWrap(True)
        phrase.setStyleSheet("font-weight: bold; padding: 6px 0;")
        layout.addWidget(phrase)

        self.input = PasteBlockedLineEdit()
        layout.addWidget(self.input)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_button = buttons.button(QDialogButtonBox.Ok)
        self.ok_button.setText("End session")
        self.ok_button.setEnabled(False)
        self.input.textChanged.connect(lambda text: self.ok_button.setEnabled(text == EXIT_PHRASE))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


# ---------- main window ----------

class ReaderWindow(QWidget):
    def __init__(self, store: Store, session: dict):
        super().__init__()
        self.store = store
        self.session = session
        self.locked = True
        self.paused_at = None  # set while call mode is on

        self.setWindowTitle("Sticky Reader")
        # On top of everything; title bar stays (so you can move it) but no close/minimize/maximize buttons
        self.setWindowFlags(
            Qt.Window | Qt.WindowStaysOnTopHint | Qt.CustomizeWindowHint | Qt.WindowTitleHint
        )
        enable_glass(self)
        self.setMinimumSize(320, 400)

        # Saves window position, size and opacity half a second after the last change
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(500)
        self.save_timer.timeout.connect(self.save_state)

        settings = store.settings()
        self.restore_geometry(settings.get("window"))

        # Header: settings cog | time left | streak flame
        self.timer_label = QLabel(alignment=Qt.AlignCenter)
        self.timer_label.setStyleSheet("font-size: 22px; font-weight: 600;")
        self.caption_label = QLabel("reading time left", alignment=Qt.AlignCenter)
        self.caption_label.setStyleSheet("color: #888; font-size: 11px;")
        self.streak_badge = StreakBadge()
        self.settings_button = icon_button("settings", "Settings", self.open_settings, size=40)

        center = QVBoxLayout()
        center.setSpacing(0)
        center.addWidget(self.timer_label)
        center.addWidget(self.caption_label)

        top = QHBoxLayout()
        top.addWidget(self.settings_button, alignment=Qt.AlignTop)
        top.addLayout(center, stretch=1)
        top.addWidget(self.streak_badge, alignment=Qt.AlignTop)

        self.reader = BookReader(self.store)
        self.reader.page_turned.connect(self.count_page)

        # Opacity slider, bottom-left
        opacity = max(60, min(100, int(settings.get("opacity", 100))))
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(60, 100)
        self.opacity_slider.setValue(opacity)
        self.opacity_slider.setFixedWidth(90)
        self.opacity_slider.setToolTip("Window opacity")
        self.setWindowOpacity(opacity / 100)
        self.opacity_slider.valueChanged.connect(self.opacity_changed)
        opacity_label = QLabel("Opacity")
        opacity_label.setStyleSheet("color: #888; font-size: 11px;")

        # Call mode: hide the book for a call or screen share
        self.pill = CallPill()
        self.pill.resume_requested.connect(lambda: self.leave_call_mode("user"))
        self.call_button = QPushButton()
        self.call_button.setFlat(True)
        self.call_button.setStyleSheet("color: #888; font-size: 11px;")
        self.call_button.setToolTip(
            f"Hide the book for a call or screen share (Ctrl+Shift+C).\n"
            f"Reading time pauses for up to 60 minutes. {MAX_CALL_USES} uses per session."
        )
        self.call_button.clicked.connect(self.enter_call_mode)
        call_shortcut = QShortcut(QKeySequence("Ctrl+Shift+C"), self)
        call_shortcut.activated.connect(self.enter_call_mode)

        self.exit_button = QPushButton("I need to leave")
        self.exit_button.setFlat(True)
        self.exit_button.setStyleSheet("color: #888; font-size: 11px;")
        self.exit_button.clicked.connect(self.request_exit)

        bottom = QHBoxLayout()
        bottom.addWidget(opacity_label)
        bottom.addWidget(self.opacity_slider)
        bottom.addStretch()
        bottom.addWidget(self.call_button)
        bottom.addWidget(self.exit_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.addLayout(top)
        layout.addWidget(self.reader, stretch=1)
        layout.addLayout(bottom)

        self.refresh_call_button()
        self.update_streak_badge()

        self.tick = QTimer(self)
        self.tick.timeout.connect(self.update_timer)
        self.tick.start(1000)
        self.update_timer()
        self.reopen_last_book()

    # ----- remembered window state -----

    def restore_geometry(self, saved):
        self.resize(420, 600)
        if not isinstance(saved, dict):
            return
        try:
            x, y, w, h = (int(saved[key]) for key in ("x", "y", "w", "h"))
        except (KeyError, ValueError, TypeError):
            return
        # Use the saved spot only if its title bar is still on a connected screen
        title_bar = QPoint(x + 60, y + 15)
        if any(screen.availableGeometry().contains(title_bar) for screen in QGuiApplication.screens()):
            self.resize(max(320, w), max(400, h))
            self.move(x, y)

    def save_state(self):
        settings = self.store.settings()
        settings["window"] = {"x": self.x(), "y": self.y(), "w": self.width(), "h": self.height()}
        settings["opacity"] = self.opacity_slider.value()
        self.store.save_settings(settings)

    def opacity_changed(self, value: int):
        self.setWindowOpacity(value / 100)
        self.save_timer.start()

    def moveEvent(self, event):
        self.save_timer.start()
        super().moveEvent(event)

    def resizeEvent(self, event):
        self.save_timer.start()
        super().resizeEvent(event)

    # ----- books -----

    def reopen_last_book(self):
        self.reader.start()  # your last book, or the library if there isn't one

    def count_page(self):
        if not self.locked:  # only pages turned during the session count
            return
        self.session["pages"] = int(self.session.get("pages", 0)) + 1
        self.store.save_session(self.session)

    # ----- settings -----

    def open_settings(self):
        settings = self.store.settings()
        base = int(settings.get("session_minutes", DEFAULT_MINUTES))
        offset = int(settings.get("streak_offset", 0))
        streak = current_streak(completed_days(self.store.history_path), date.today())
        turn = self.reader.turn
        dialog = SettingsDialog(
            self, base, MIN_MINUTES, MAX_MINUTES, streak,
            session_minutes(base, streak, offset), str(self.store.settings_path.parent), turn.state,
            crash_reports=bool(settings.get("crash_reports", False)),
        )
        if dialog.exec() != QDialog.Accepted:
            return

        # Session length and crash reports first: both save settings.json from the copy loaded above
        changed = False
        if dialog.minutes() != base:
            settings["session_minutes"] = dialog.minutes()
            settings["streak_offset"] = streak  # step-ups start again from the new length
            changed = True
        if dialog.crash_reports() != bool(settings.get("crash_reports", False)):
            settings["crash_reports"] = dialog.crash_reports()
            changed = True
            if dialog.crash_reports():
                start_crash_reports()
            else:
                stop_crash_reports()
        if changed:
            self.store.save_settings(settings)

        # Page-turn choices next: each change saves itself (so this must come after the save above)
        for key, value in dialog.turn_choices().items():
            if turn[key] != value:
                turn.set(key, value)

    # ----- call mode -----

    def call_uses_left(self) -> int:
        return max(0, MAX_CALL_USES - int(self.session.get("call_uses", 0)))

    def refresh_call_button(self):
        left = self.call_uses_left()
        self.call_button.setText(f"Call mode ({left} left)")
        self.call_button.setEnabled(left > 0)

    def enter_call_mode(self):
        if not self.locked or self.paused_at is not None or self.call_uses_left() <= 0:
            return
        self.paused_at = time.time()
        # Saved now, so a force-quit during the call can't reset the count or make the pause last forever
        self.session["paused_at"] = self.paused_at
        self.session["call_uses"] = int(self.session.get("call_uses", 0)) + 1
        self.store.save_session(self.session)
        self.refresh_call_button()
        self.pill.show_at_top()
        self.update_timer()
        self.hide()

    def leave_call_mode(self, ended_by: str):
        if self.paused_at is None:
            return
        now = time.time()
        paused = max(0.0, min(now - self.paused_at, CALL_MODE_SECONDS))
        self.session["start"] += paused  # the pause doesn't count against reading time
        self.session.pop("paused_at", None)
        self.store.save_session(self.session)
        self.store.log({"event": "call_mode", "started": self.paused_at, "ended": now, "ended_by": ended_by})
        self.paused_at = None
        self.pill.hide()
        self.show()
        self.raise_()
        self.activateWindow()
        self.update_timer()

    # ----- session -----

    def remaining(self) -> int:
        end = self.session["start"] + self.session["length"]
        return max(0, int(end - time.time()))

    def update_streak_badge(self):
        days = completed_days(self.store.history_path)
        today = date.today()
        self.streak_badge.set_streak(current_streak(days, today), today in days)

    def update_timer(self):
        if self.paused_at is not None:  # call mode: the reading clock is stopped
            left = CALL_MODE_SECONDS - int(time.time() - self.paused_at)
            if left <= 0:
                self.leave_call_mode("timeout")
            else:
                self.pill.set_text(f"Reading paused · back in {left // 60}:{left % 60:02d}")
            return

        left = self.remaining()
        if left == 0:
            self.complete()
            return
        h, rem = divmod(left, 3600)
        m, s = divmod(rem, 60)
        self.timer_label.setText(f"{h}:{m:02d}:{s:02d}")

    def end_session(self, outcome: str):
        self.locked = False
        self.tick.stop()
        self.store.log({**self.session, "ended": time.time(), "outcome": outcome})
        self.store.clear_session()

    def complete(self):
        self.end_session("completed")
        self.timer_label.setText("Session complete")
        self.caption_label.hide()
        self.update_streak_badge()  # the session just logged counts for today, so the flame lights up
        self.exit_button.hide()
        self.call_button.hide()
        # Normal window again: close/minimize buttons return, no longer forced on top
        self.setWindowFlags(Qt.Window)
        self.show()

    def request_exit(self):
        if ExitDialog(self).exec() == QDialog.Accepted:
            self.end_session("exited")
            self.close()

    def closeEvent(self, event):
        # Also catches Alt+F4, Cmd+W and Cmd+Q while locked
        if self.locked:
            event.ignore()
        else:
            self.save_state()
            event.accept()

    def changeEvent(self, event):
        # If anything minimizes the window, pop straight back up
        if event.type() == QEvent.WindowStateChange and self.locked and self.isMinimized():
            QTimer.singleShot(0, self.showNormal)
        super().changeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setOrganizationName(APP_NAME)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(stylesheet())
    app.setWindowIcon(QIcon(str(resource_path("app.ico"))))
    setup_crash_reports(Store())


    store = Store()
    session = get_or_start_session(store)
    window = ReaderWindow(store, session)
    window.show()
    sys.exit(app.exec())