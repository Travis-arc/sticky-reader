import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QStackedWidget, QSizePolicy,
)
from ebooklib import epub, ITEM_DOCUMENT, ITEM_IMAGE, ITEM_COVER
from contents_dialog import choose_chapter

from page_view import PageView
from icons import icon_button, text_button

POSITION_SCALE = 10000  # saved position = chapter * 10000 + how far through the chapter (0-9999)
BODY_RE = re.compile(r"<body[^>]*>(.*)</body>", re.S | re.I)
SVG_IMAGE_RE = re.compile(
    r"<svg\b.*?<image\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*?>.*?</svg>", re.S | re.I
)


def body_of(html: str) -> str:
    """Just the part inside <body>, with SVG-wrapped images (common on covers) turned into plain images."""
    match = BODY_RE.search(html)
    body = match.group(1) if match else html
    return SVG_IMAGE_RE.sub(r'<p align="center"><img src="\1"></p>', body)


def flatten_toc(entries, out: list, deep: bool):
    """Collect (title, href) from the table of contents. deep=False keeps top-level entries only."""
    for entry in entries:
        if isinstance(entry, tuple):  # (Section, [children])
            section, children = entry
            if getattr(section, "href", None):
                out.append((section.title, section.href))
            if deep:
                flatten_toc(children, out, deep)
        elif isinstance(entry, list):
            flatten_toc(entry, out, deep)
        elif getattr(entry, "href", None):
            out.append((entry.title, entry.href))


def find_fragment(body: str, fragment: str):
    """Where in this file does the element with id/name == fragment begin? None if not found."""
    pattern = re.compile(
        r"<[a-zA-Z][^>]*?\b(?:id|name)\s*=\s*[\"']" + re.escape(fragment) + r"[\"']", re.I
    )
    match = pattern.search(body)
    if not match:
        return None
    start = match.start()
    # If the anchor sits inside a heading or paragraph, begin the chapter at that opening tag
    tail = body[max(0, start - 400):start]
    opener = re.search(r"<(?:h[1-6]|p|div|section)\b[^>]*>\s*$", tail, re.I)
    return start - len(tail) + opener.start() if opener else start


def slice_range(bodies: list, start: tuple, end):
    """Text from (file, offset) up to (file, offset), possibly spanning whole files in between."""
    i, offset = start
    end_i, end_offset = end if end else (len(bodies) - 1, len(bodies[-1]))
    if i == end_i:
        return bodies[i][offset:end_offset]
    return bodies[i][offset:] + "".join(bodies[i + 1:end_i]) + bodies[end_i][:end_offset]


def build_chapters(book, items) -> list:
    """Return [(title, html), ...] following the book's table of contents."""
    bodies = [body_of(item.get_content().decode("utf-8", errors="replace")) for item in items]
    by_name = {Path(item.get_name()).name: i for i, item in enumerate(items)}

    toc = []
    flatten_toc(book.toc, toc, deep=False)  # top-level entries only: these are the real chapters
    if len(toc) < 3:  # just a wrapper like "Contents", or a few big parts: go one level deeper
        toc = []
        flatten_toc(book.toc, toc, deep=True)

    points = []  # (file index, offset in that file, title)
    for title, href in toc:
        name, _, fragment = href.partition("#")
        index = by_name.get(Path(name).name)
        if index is None:
            continue
        offset = find_fragment(bodies[index], fragment) if fragment else 0
        points.append((index, offset or 0, (title or "").strip()))
    points.sort(key=lambda p: (p[0], p[1]))

    unique = []  # two entries pointing at the same spot are one chapter
    for point in points:
        if not unique or unique[-1][:2] != point[:2]:
            unique.append(point)
    points = unique

    if not points:  # no usable table of contents: fall back to one chapter per file
        return [("", body) for body in bodies]

    chapters = []
    for n, (index, offset, title) in enumerate(points):
        start = (0, 0) if n == 0 else (index, offset)  # front matter joins chapter 1
        end = (points[n + 1][0], points[n + 1][1]) if n + 1 < len(points) else None
        chapters.append((title, slice_range(bodies, start, end)))
    return chapters


class EpubReader(QWidget):
    progress = Signal(str, int)
    open_requested = Signal()
    page_turned = Signal()  # the user turned a page (jumps from the contents don't count)

    def __init__(self, turn):
        super().__init__()
        self.turn = turn
        self.path = None
        self.chapters = []
        self.chapter = 0

        self.view = PageView(self.turn)
        self.view.layout_changed.connect(self._layout_changed)
        self.view.clicked_side.connect(self._clicked_side)
        self.view.wheeled.connect(self._wheeled)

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

        # Toolbar
        self.label = QLabel("", alignment=Qt.AlignCenter)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # the label yields space, never the buttons
        self.label.setStyleSheet("color: #888; font-size: 11px;")
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 2)
        bar.setSpacing(2)
        bar.addWidget(icon_button("back", "Back to your library", lambda: self.open_requested.emit()))
        bar.addWidget(icon_button("contents", "Chapters", self.show_contents))
        bar.addSpacing(4)
        bar.addWidget(icon_button("prev", "Previous page", self.prev_page))
        bar.addWidget(self.label, stretch=1)
        bar.addWidget(icon_button("next", "Next page", self.next_page))
        bar.addSpacing(4)
        bar.addWidget(text_button("A−", "Smaller text", lambda: self.view.change_font(-1)))
        bar.addWidget(text_button("A+", "Larger text", lambda: self.view.change_font(1)))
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

    def _tool(self, text, slot, tip):
        button = QPushButton(text)
        button.setToolTip(tip)
        button.setFlat(True)
        button.setStyleSheet("padding: 4px 6px;")
        button.clicked.connect(slot)
        return button

    # ----- opening -----

    def open_book(self, path: str, position: int = 0) -> bool:
        self.path = None  # so nothing is saved against the wrong book while loading
        try:
            book = epub.read_epub(path, options={"ignore_ncx": False})
        except Exception:
            return self._fail("Couldn't open that file. Try another EPUB.")

        items = []
        for entry in book.spine:
            idref = entry[0] if isinstance(entry, tuple) else entry
            linear = entry[1] if isinstance(entry, tuple) and len(entry) > 1 else "yes"
            item = book.get_item_with_id(idref)
            if item is not None and linear != "no" and item.get_type() == ITEM_DOCUMENT:
                items.append(item)
        if not items:
            return self._fail("That EPUB has no readable chapters. It may be protected (DRM).")

        self.view.images = {}
        for kind in (ITEM_IMAGE, ITEM_COVER):
            for image in book.get_items_of_type(kind):
                self.view.images[Path(image.get_name()).name] = image.get_content()

        self.chapters = build_chapters(book, items)
        chapter, within = divmod(max(0, position), POSITION_SCALE)
        self.chapter = min(chapter, len(self.chapters) - 1)
        self.path = path
        self.stack.setCurrentIndex(1)
        self.view.set_html(self.chapters[self.chapter][1], within / POSITION_SCALE)
        self.view.setFocus()
        return True

    def _fail(self, text: str) -> bool:
        self.message.setText(text)
        self.stack.setCurrentIndex(0)
        self.label.setText("")
        return False

    # ----- turning pages -----

    def _show_chapter(self, index: int, at_end: bool = False, direction: int = 0):
        self.chapter = index
        self.view.set_html(self.chapters[index][1], 0.0, at_end, direction)

    def show_contents(self):
        if not self.path:
            return
        picked = choose_chapter(self, [title for title, _html in self.chapters], self.chapter)
        if picked is not None and picked != self.chapter:
            self._show_chapter(picked)  # a jump, so no page-turn animation

    def next_page(self):
        if not self.path:
            return
        if self.view.flip(1):
            self.page_turned.emit()
        elif self.chapter + 1 < len(self.chapters):
            self._show_chapter(self.chapter + 1, direction=1)
            self.page_turned.emit()

    def prev_page(self):
        if not self.path:
            return
        if self.view.flip(-1):
            self.page_turned.emit()
        elif self.chapter > 0:
            self._show_chapter(self.chapter - 1, at_end=True, direction=-1)
            self.page_turned.emit()

    def _go(self, step: int):
        self.next_page() if step > 0 else self.prev_page()

    def _key_turn(self, step: int):
        if self.turn["keys"]:
            self._go(step)

    def _clicked_side(self, side: int):
        if self.turn["click"]:
            self._go(side)

    def _wheeled(self, direction: int):
        if self.turn["wheel"]:
            self._go(direction)

    # ----- progress -----

    def _layout_changed(self):
        if not self.path:
            return
        title = self.chapters[self.chapter][0]
        self.label.setText(
            f"Ch. {self.chapter + 1}/{len(self.chapters)} · "
            f"p. {self.view.current_page() + 1}/{self.view.page_count()}"
        )
        self.label.setToolTip(title)
        within = min(int(self.view.fraction() * POSITION_SCALE), POSITION_SCALE - 1)
        self.progress.emit(self.path, self.chapter * POSITION_SCALE + within)