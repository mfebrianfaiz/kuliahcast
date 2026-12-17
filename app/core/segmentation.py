"""Membagi teks menjadi bab: pakai struktur asli dokumen bila ada, lalu pola judul, lalu panjang."""
import re
from dataclasses import dataclass

from .summarization import top_keywords
from .textutils import HEADING_MARK, split_sentences, word_count

TARGET_PART_WORDS = 450  # sekitar 3 menit audio
MAX_CHAPTER_WORDS = 700  # bab lebih panjang dari ini dipecah lagi
SINGLE_TITLE = "Dokumen"

_KEYWORD_HEADING = re.compile(r"^(bab|chapter|bagian|#+)\s*\S+", re.IGNORECASE)
# Penomoran harus bertitik ("3.1 Judul", "2. Judul"), supaya baris tabel "1 Nama" tidak dianggap judul.
_NUMBERED_HEADING = re.compile(r"^(?!\d{1,2}\.\d{2}\s)(\d+(\.\d+)+|\d+[.)])\s+[A-ZÀ-Ý]")
_MAX_HEADING_LENGTH = 70
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


@dataclass
class Chapter:
    title: str
    text: str


def segment_chapters(text: str, min_words: int = 0) -> list[Chapter]:
    chapters, has_headings = _split_by_headings(text)
    if not has_headings:
        return _untitled_document(text)
    chapters = _merge_short(chapters, min_words)
    return [part for chapter in chapters for part in _split_long(chapter)]


def single_chapter(text: str, title: str = SINGLE_TITLE) -> list[Chapter]:
    """Seluruh dokumen sebagai satu audio utuh."""
    return [Chapter(title or SINGLE_TITLE, _flatten(text.replace(HEADING_MARK, "")))]


def split_by_words(text: str, target_words: int = TARGET_PART_WORDS, title: str | None = None) -> list[Chapter]:
    """Memecah di batas paragraf (atau kalimat) menjadi bagian sekitar target_words kata."""
    parts = _group_paragraphs(text.replace(HEADING_MARK, ""), target_words)
    return [Chapter(_part_title(title, number, len(parts), part), _flatten(part))
            for number, part in enumerate(parts, 1)]


def _flatten(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _untitled_document(text: str) -> list[Chapter]:
    if word_count(text) > MAX_CHAPTER_WORDS:
        return split_by_words(text)
    return [Chapter(SINGLE_TITLE, _flatten(text))]


def _is_heading(line: str, structured: bool) -> bool:
    if line.startswith(HEADING_MARK):
        return True
    if structured:  # struktur asli tersedia: jangan menebak dari pola teks
        return False
    if len(line) >= _MAX_HEADING_LENGTH or line.endswith((".", "!", "?", ",", ";", ":")):
        return False
    return bool(_KEYWORD_HEADING.match(line) or _NUMBERED_HEADING.match(line))


def _split_by_headings(text: str) -> tuple[list[Chapter], bool]:
    structured = HEADING_MARK in text
    chapters: list[Chapter] = []
    current: Chapter | None = None
    has_headings = False
    for line in text.split("\n"):
        if not line:
            if current is not None:
                current.text += "\n\n"
            continue
        if _is_heading(line, structured):
            has_headings = True
            current = Chapter(title=line.lstrip(HEADING_MARK + "# ").strip(), text="")
            chapters.append(current)
            continue
        if current is None:
            current = Chapter(title="Pendahuluan", text="")
            chapters.append(current)
        current.text += line + " "
    return [c for c in chapters if word_count(c.text) > 0], has_headings


def _merge_short(chapters: list[Chapter], min_words: int) -> list[Chapter]:
    merged: list[Chapter] = []
    carry = ""
    for chapter in chapters:
        text = carry + chapter.text
        carry = ""
        if word_count(text) >= min_words:
            merged.append(Chapter(chapter.title, text))
        elif merged:
            merged[-1].text += f"\n\n{chapter.title}. {chapter.text}"
        else:
            carry = f"{chapter.title}. {text}\n\n"
    if carry:
        merged.append(Chapter(SINGLE_TITLE, carry.strip()))
    return merged


def _split_long(chapter: Chapter) -> list[Chapter]:
    if word_count(chapter.text) <= MAX_CHAPTER_WORDS:
        return [Chapter(chapter.title, _flatten(chapter.text))]
    return split_by_words(chapter.text, title=chapter.title)


def _group_paragraphs(text: str, target: int) -> list[str]:
    limit = target + target // 3  # boleh sedikit melewati target agar tidak memotong paragraf
    units = [u for p in _PARAGRAPH_BREAK.split(text) if p.strip() for u in _break_paragraph(p, target)]
    groups: list[str] = []
    current, size = [], 0
    for unit in units:
        words = word_count(unit)
        if current and size + words > limit:
            groups.append("\n\n".join(current))
            current, size = [], 0
        current.append(unit)
        size += words
    if current:
        tail = "\n\n".join(current)
        if groups and size < target // 3:  # sisa terlalu pendek: gabung ke bagian sebelumnya
            groups[-1] += "\n\n" + tail
        else:
            groups.append(tail)
    return groups


def _break_paragraph(paragraph: str, target: int) -> list[str]:
    """Paragraf yang lebih panjang dari target dipecah per kalimat."""
    if word_count(paragraph) <= target:
        return [paragraph]
    pieces, buffer = [], ""
    for sentence in split_sentences(_flatten(paragraph)):
        if buffer and word_count(buffer + " " + sentence) > target:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer = f"{buffer} {sentence}".strip()
    return pieces + ([buffer] if buffer else [])


def _part_title(title: str | None, number: int, total: int, text: str) -> str:
    if title:
        return title if total == 1 else f"{title} ({number}/{total})"
    keywords = ", ".join(top_keywords(text))
    return f"Bagian {number}: {keywords}" if keywords else f"Bagian {number}"
