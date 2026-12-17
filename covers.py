from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtPdf import QPdfDocument
from ebooklib import epub, ITEM_COVER, ITEM_IMAGE

COVER_W, COVER_H = 240, 340  # stored at 2x so thumbnails stay sharp on high-DPI screens
PALETTE = ["#6d597a", "#355070", "#b56576", "#2a6f6b", "#8a5a44", "#4a5a8a"]


def details(path: str):
    """(title, cover image) for a PDF or EPUB. Either can be None."""
    if path.lower().endswith(".epub"):
        return _epub_details(path)
    return _pdf_details(path)


def _on_white(image: QImage) -> QImage:
    canvas = QImage(image.size(), QImage.Format_RGB32)
    canvas.fill(QColor("#ffffff"))
    painter = QPainter(canvas)
    painter.drawImage(0, 0, image)
    painter.end()
    return canvas


def _pdf_details(path: str):
    doc = QPdfDocument()
    if doc.load(path) != QPdfDocument.Error.None_ or doc.pageCount() < 1:
        return None, None
    title = str(doc.metaData(QPdfDocument.MetaDataField.Title) or "").strip()
    page = doc.pagePointSize(0)
    if page.width() <= 0 or page.height() <= 0:
        return title or None, None
    scale = COVER_H / page.height()
    image = doc.render(0, QSize(max(1, int(page.width() * scale)), COVER_H))
    doc.close()
    return title or None, image


def _epub_details(path: str):
    book = epub.read_epub(path, options={"ignore_ncx": True})
    titles = book.get_metadata("DC", "title")
    title = titles[0][0].strip() if titles else None

    candidates = [item.get_content() for item in book.get_items_of_type(ITEM_COVER)]
    for _name, attrs in book.get_metadata("OPF", "cover"):  # the book's own "this is the cover" pointer
        item = book.get_item_with_id(attrs.get("content", ""))
        if item is not None:
            candidates.append(item.get_content())
    candidates += [item.get_content() for item in book.get_items_of_type(ITEM_IMAGE)]

    for data in candidates:
        image = QImage.fromData(data)
        if not image.isNull() and image.width() >= 200 and image.height() >= 250:  # skip logos and icons
            return title, image
    return title, None


def save_thumbnail(image: QImage, dest: Path) -> bool:
    fitted = image.scaled(COVER_W, COVER_H, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return _on_white(fitted).save(str(dest), "PNG")


def placeholder(title: str) -> QImage:
    """A plain coloured cover with the title, for books that have none."""
    image = QImage(COVER_W, COVER_H, QImage.Format_RGB32)
    image.fill(QColor(PALETTE[sum(map(ord, title)) % len(PALETTE)]))
    painter = QPainter(image)
    painter.setPen(QColor("#ffffff"))
    font = QFont()
    font.setPointSize(16)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(QRectF(18, 18, COVER_W - 36, COVER_H - 36), Qt.AlignCenter | Qt.TextWordWrap, title)
    painter.end()
    return image