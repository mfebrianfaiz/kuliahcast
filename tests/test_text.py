from app.core.cleaning import clean_text
from app.core.segmentation import segment_chapters
from app.core.summarization import summarize
from app.core.textutils import word_count

SENTENCE = "Sistem multimedia menggabungkan teks, gambar, audio, dan video dalam satu sistem."


def test_clean_removes_page_numbers_and_repeated_headers():
    raw = "Header Kampus\nIsi kalimat pertama.\n12\nHeader Kampus\nIsi kalimat kedua.\nHeader Kampus\n"
    cleaned = clean_text(raw)
    assert "Header Kampus" not in cleaned
    assert "12" not in cleaned
    assert "Isi kalimat kedua." in cleaned


def test_clean_joins_hyphenated_words():
    assert "terpotong" in clean_text("kata ter-\npotong di sini")


def test_clean_keeps_repeated_chapter_headings():
    raw = "Bab 1\nisi\nBab 1\nisi\nBab 1\nisi"
    assert clean_text(raw).count("Bab 1") == 3


def test_segment_by_headings():
    text = "Bab 1 Pengantar\nIsi bab satu di sini.\nBab 2 Kompresi\nIsi bab dua di sini."
    chapters = segment_chapters(text)
    assert [c.title for c in chapters] == ["Bab 1 Pengantar", "Bab 2 Kompresi"]


def test_segment_does_not_treat_lowercase_numbered_line_as_heading():
    chapters = segment_chapters("Bab 1 Awal\n3 kali percobaan dilakukan\nIsi lain.")
    assert len(chapters) == 1


def test_segment_falls_back_to_parts_without_headings():
    text = " ".join([SENTENCE] * 90)
    chapters = segment_chapters(text)
    assert len(chapters) > 1
    assert chapters[0].title.startswith("Bagian 1")


def test_summarize_shortens_text():
    text = " ".join(f"{SENTENCE[:-1]} nomor {i}." for i in range(20))
    assert word_count(summarize(text, 0.4)) < word_count(text)


def test_summarize_full_ratio_keeps_text():
    assert summarize(SENTENCE, 1.0) == SENTENCE


def test_segment_ignores_table_row_numbers():
    text = "3.1 Dimensi\nIsi dimensi satu.\n1 Focus on Value\nbaris tabel\n2 Progress Iteratively\nbaris lain"
    assert [c.title for c in segment_chapters(text)] == ["3.1 Dimensi"]


def test_segment_merges_short_chapters():
    long_body = " ".join(["kata"] * 50)
    text = f"Bab 1 Panjang\n{long_body}\nBab 2 Pendek\nhanya sedikit isi."
    chapters = segment_chapters(text, min_words=40)
    assert len(chapters) == 1
    assert "Bab 2 Pendek" in chapters[0].text


def test_segment_ignores_clock_times():
    assert [c.title for c in segment_chapters("Bab 1 Awal\n09.00 WIB pembeli mengajukan\nisi lain")] == ["Bab 1 Awal"]


PARAGRAPH = " ".join(["Kompresi audio mengurangi ukuran data suara dengan membuang bagian yang sulit terdengar."] * 4)


def long_doc(paragraphs):
    return "\n\n".join(PARAGRAPH for _ in range(paragraphs))


def test_untitled_long_document_is_split_at_paragraphs_with_keyword_titles():
    chapters = segment_chapters(long_doc(40))
    assert len(chapters) > 3
    assert all(150 <= word_count(c.text) <= 600 for c in chapters)
    assert chapters[0].title.startswith("Bagian 1: ") and "kompresi" in chapters[0].title.lower()


def test_untitled_short_document_stays_single():
    chapters = segment_chapters(long_doc(3))
    assert [c.title for c in chapters] == ["Dokumen"]


def test_overlong_chapter_is_split_but_keeps_title():
    chapters = segment_chapters("Bab 1 Besar\n" + long_doc(40) + "\nBab 2 Kecil\n" + long_doc(3))
    titles = [c.title for c in chapters]
    assert titles[0].startswith("Bab 1 Besar (1/") and titles[-1] == "Bab 2 Kecil"


def test_structured_headings_disable_pattern_guessing():
    from app.core.textutils import HEADING_MARK

    text = f"{HEADING_MARK}Pengantar\nisi pengantar\n3.1 Dimensi Palsu\nisi lain\n{HEADING_MARK}Penutup\nisi penutup"
    assert [c.title for c in segment_chapters(text)] == ["Pengantar", "Penutup"]


def test_merge_modes_helpers():
    from app.core.segmentation import single_chapter, split_by_words

    assert len(single_chapter(long_doc(40), "Materi")) == 1
    assert len(split_by_words(long_doc(40), 300)) > 3
