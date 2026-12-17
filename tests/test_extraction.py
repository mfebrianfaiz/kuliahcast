import pytest
from docx import Document

from app.core.extraction import EmptyDocumentError, UnsupportedFormatError, extract_text


def test_reads_txt(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("Halo dunia", encoding="utf-8")
    assert extract_text(path) == "Halo dunia"


def test_reads_docx(tmp_path):
    path = tmp_path / "a.docx"
    document = Document()
    document.add_paragraph("Paragraf satu")
    document.add_paragraph("Paragraf dua")
    document.save(path)
    assert extract_text(path) == "Paragraf satu\n\nParagraf dua"


def test_rejects_unsupported_and_empty(tmp_path):
    with pytest.raises(UnsupportedFormatError):
        extract_text(tmp_path / "a.png")
    empty = tmp_path / "e.txt"
    empty.write_text("  \n ")
    with pytest.raises(EmptyDocumentError):
        extract_text(empty)


def test_docx_heading_styles_become_chapter_markers(tmp_path):
    from app.core.segmentation import segment_chapters

    path = tmp_path / "b.docx"
    document = Document()
    document.add_heading("Pengantar", level=1)
    document.add_paragraph("Isi pengantar yang cukup untuk dibacakan.")
    document.add_heading("Kompresi", level=1)
    document.add_paragraph("Isi bab kompresi yang juga cukup panjang.")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "isi tabel tidak dibaca"
    document.save(path)

    text = extract_text(path)
    assert "isi tabel" not in text
    assert [c.title for c in segment_chapters(text)] == ["Pengantar", "Kompresi"]


def test_pdf_bookmarks_become_chapter_markers(tmp_path):
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    from app.core.segmentation import segment_chapters

    path = tmp_path / "b.pdf"
    pdf = canvas.Canvas(str(path))
    for number, (title, body) in enumerate([("Pengantar", "Isi pengantar dokumen ini."), ("Penutup", "Isi penutup dokumen ini.")]):
        pdf.drawString(72, 700, body)
        pdf.bookmarkPage(f"p{number}")
        pdf.addOutlineEntry(title, f"p{number}", level=0)
        pdf.showPage()
    pdf.save()

    assert [c.title for c in segment_chapters(extract_text(path))] == ["Pengantar", "Penutup"]
