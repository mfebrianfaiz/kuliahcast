"""Fungsi kecil yang dipakai bersama oleh modul pengolahan teks."""
import re

HEADING_MARK = "\ue000"  # penanda baris judul yang berasal dari struktur asli dokumen
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"\S+")


def word_count(text: str) -> int:
    return len(_WORD.findall(text))


def split_sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(text) if s.strip()]
