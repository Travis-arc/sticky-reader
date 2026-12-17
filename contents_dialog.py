from PySide6.QtCore import Qt
from PySide6.QtPdf import QPdfBookmarkModel
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QPushButton, QSpinBox, QTreeView, QVBoxLayout,
)
from glass import enable_glass


def _dialog(parent, title: str) -> QDialog:
    dialog = QDialog(parent)
    enable_glass(dialog)
    dialog.setWindowTitle(title)
    dialog.setWindowFlag(Qt.WindowStaysOnTopHint, True)  # otherwise it can open behind our always-on-top window
    dialog.resize(360, 480)
    return dialog


def choose_chapter(parent, titles: list, current: int):
    """Show the chapter list; return the index picked, or None if cancelled."""
    dialog = _dialog(parent, "Chapters")
    layout = QVBoxLayout(dialog)

    listing = QListWidget()
    for number, title in enumerate(titles, start=1):
        listing.addItem(f"{number}.  {title or 'Untitled'}")
    listing.setCurrentRow(current)
    listing.scrollToItem(listing.item(current), QAbstractItemView.PositionAtCenter)
    listing.itemActivated.connect(lambda _item: dialog.accept())  # Enter or double-click
    layout.addWidget(listing)

    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("Go")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)

    if dialog.exec() == QDialog.Accepted and listing.currentRow() >= 0:
        return listing.currentRow()
    return None


def choose_pdf_page(parent, doc, current_page: int):
    """Show the PDF's bookmarks (if any) and a go-to-page box; return a 0-based page, or None."""
    dialog = _dialog(parent, "Contents")
    layout = QVBoxLayout(dialog)
    chosen = {"page": None}

    model = QPdfBookmarkModel(dialog)
    model.setDocument(doc)
    page_role = QPdfBookmarkModel.Role.Page
    page_role = getattr(page_role, "value", page_role)

    if model.rowCount() > 0:
        tree = QTreeView()
        tree.setModel(model)
        tree.setHeaderHidden(True)
        tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        tree.expandToDepth(0)

        def pick(index):
            page = index.siblingAtColumn(0).data(page_role)
            if page is not None:
                chosen["page"] = int(page)
                dialog.accept()

        tree.activated.connect(pick)  # Enter or double-click
        layout.addWidget(tree, stretch=1)
    else:
        note = QLabel("This PDF has no table of contents. You can still jump to a page below.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    row = QHBoxLayout()
    row.addWidget(QLabel("Go to page"))
    spin = QSpinBox()
    spin.setRange(1, max(1, doc.pageCount()))
    spin.setValue(current_page + 1)
    go = QPushButton("Go")
    go.setDefault(True)

    def go_to_page():
        chosen["page"] = spin.value() - 1
        dialog.accept()

    go.clicked.connect(go_to_page)
    row.addWidget(spin)
    row.addWidget(go)
    row.addStretch()
    layout.addLayout(row)

    dialog.exec()
    return chosen["page"]