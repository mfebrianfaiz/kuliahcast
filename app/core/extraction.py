"""Membaca teks dari .txt, .pdf, dan .docx.

Judul yang berasal dari struktur asli dokumen (gaya Heading di Word, bookmark di PDF)
ditandai dengan HEADING_MARK di awal baris, sehingga tidak perlu ditebak dari pola teks.
"""
from pathlib import Path

from .textutils import HEADING_MARK

PDF_BOOKMARK_DEPTH = 2  # hanya dua tingkat teratas dipakai sebagai bab


class UnsupportedFormatError(ValueError):
    """Format file belum didukung."""


class EmptyDocumentError(ValueError):
    """Tidak ada teks yang bisa dibaca (mis. PDF hasil scan)."""


def _read_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _is_heading_style(style_name: str) -> bool:
    name = (style_name or "").lower()
    return name == "title" or name.startswith("heading")


def _read_docx(path: Path) -> str:
    from docx import Document

    blocks = []
    for paragraph in Document(path).paragraphs:  # tabel tidak ikut terbaca
        text = paragraph.text.strip()
        if not text:
            continue
        style = paragraph.style.name if paragraph.style is not None else ""
        blocks.append(HEADING_MARK + text if _is_heading_style(style) else text)
    return "\n\n".join(blocks)


def _pdf_bookmarks(reader) -> dict[int, list[str]]:
    """Peta nomor halaman -> judul bookmark yang dimulai di halaman itu."""
    found: dict[int, list[str]] = {}

    def walk(items, depth: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, depth + 1)
            elif depth < PDF_BOOKMARK_DEPTH:
                try:
                    page = reader.get_destination_page_number(item)
                except Exception:
                    continue
                if page >= 0 and str(item.title).strip():
                    found.setdefault(page, []).append(str(item.title).strip())

    try:
        walk(reader.outline, 0)
    except Exception:
        return {}
    return found


def _read_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    bookmarks = _pdf_bookmarks(reader)
    pages = []
    for number, page in enumerate(reader.pages):
        marks = "".join(f"{HEADING_MARK}{title}\n" for title in bookmarks.get(number, []))
        pages.append(marks + (page.extract_text() or ""))
    return "\n\n".join(pages)


_READERS = {".txt": _read_txt, ".pdf": _read_pdf, ".docx": _read_docx}
SUPPORTED_SUFFIXES = tuple(_READERS)


def extract_text(path: Path) -> str:
    reader = _READERS.get(path.suffix.lower())
    if reader is None:
        raise UnsupportedFormatError("Format file harus .txt, .pdf, atau .docx.")
    text = reader(path).strip()
    if not text.replace(HEADING_MARK, "").strip():
        raise EmptyDocumentError(
            "Tidak ada teks yang bisa dibaca. Jika PDF hasil scan, butuh OCR."
        )
    return text
