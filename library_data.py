import hashlib
import time
from pathlib import Path

from PySide6.QtGui import QPixmap

import covers


class Library:
    def __init__(self, store):
        self.store = store
        self.covers = store.settings_path.parent / "covers"
        self.covers.mkdir(parents=True, exist_ok=True)

    # ----- storage -----

    @staticmethod
    def _new(path: str, added: float) -> dict:
        # "cover": None means "not tried yet"; "" means "tried, this book has none"
        return {"title": Path(path).stem, "cover": None, "added": added, "last_opened": 0, "progress": 0.0}

    def _load(self) -> dict:
        data = self.store.library()
        data.setdefault("pages", {})
        if "books" not in data:  # first run with a library: adopt the books read before it existed
            data["books"] = {path: self._new(path, 0) for path in data["pages"]}
            last = data.get("last_book")
            if last in data["books"]:
                data["books"][last]["last_opened"] = time.time()
            self.store.save_library(data)
        return data

    # ----- the shelf -----

    def books(self) -> list:
        """[(path, info), ...] with the most recently opened first."""
        items = list(self._load()["books"].items())
        items.sort(key=lambda kv: (-kv[1].get("last_opened", 0), kv[1].get("title", "").lower()))
        return items

    def add(self, path: str):
        data = self._load()
        if path not in data["books"]:
            data["books"][path] = self._new(path, time.time())
            self.store.save_library(data)

    def remove(self, path: str):
        """Takes the book off the shelf. The file stays on disk, and your place is remembered if you re-add it."""
        data = self._load()
        info = data["books"].pop(path, None)
        if info and info.get("cover"):
            (self.covers / info["cover"]).unlink(missing_ok=True)
        if data.get("last_book") == path:
            data["last_book"] = None
        self.store.save_library(data)

    # ----- reading state -----

    def last_book(self):
        return self._load().get("last_book")

    def position(self, path: str) -> int:
        return int(self._load()["pages"].get(path, 0))

    def opened(self, path: str):
        data = self._load()
        data["last_book"] = path
        if path in data["books"]:
            data["books"][path]["last_opened"] = time.time()
        self.store.save_library(data)

    def update_progress(self, path: str, position: int, fraction: float):
        data = self._load()
        data["pages"][path] = position
        data["last_book"] = path
        if path in data["books"]:
            data["books"][path]["progress"] = fraction
        self.store.save_library(data)

    # ----- covers -----

    def ensure_details(self, path: str):
        """Make the title and cover thumbnail the first time a book is shown."""
        data = self._load()
        info = data["books"].get(path)
        if info is None or info.get("cover") is not None or not Path(path).exists():
            return
        title, image = None, None
        try:
            title, image = covers.details(path)
        except Exception:
            pass  # an unreadable book just gets a placeholder
        info["cover"] = ""
        if title:
            info["title"] = title.strip()
        if image is not None and not image.isNull():
            name = hashlib.sha1(path.encode("utf-8")).hexdigest()[:16] + ".png"
            if covers.save_thumbnail(image, self.covers / name):
                info["cover"] = name
        self.store.save_library(data)

    def cover_pixmap(self, info: dict) -> QPixmap:
        if info.get("cover"):
            pixmap = QPixmap(str(self.covers / info["cover"]))
            if not pixmap.isNull():
                return pixmap
        title = info.get("title") or "Untitled"
        return QPixmap.fromImage(covers.placeholder(title))