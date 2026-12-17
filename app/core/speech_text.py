"""Menyiapkan teks agar aman dibacakan mesin TTS: ganti simbol, buang karakter aneh, pecah panjang."""
import re

from .textutils import split_sentences

MAX_TTS_CHARS = 1200
_MIN_LETTERS = 3
_SPOKEN_SYMBOLS = {
    "&": " dan ", "%": " persen ", "→": " ke ", "≤": " kurang dari atau sama dengan ",
    "≥": " lebih dari atau sama dengan ", "±": " sekitar ", "Σ": " total ", "—": ", ", "–": ", ",
    "_": " ",
}
_UNSPEAKABLE = re.compile(r"[^\w\s.,;:!?()'\"/+\-]", re.UNICODE)
_LETTER = re.compile(r"[^\W\d_]")


def prepare_speech_text(text: str) -> str:
    for symbol, spoken in _SPOKEN_SYMBOLS.items():
        text = text.replace(symbol, spoken)
    text = _UNSPEAKABLE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_speakable(text: str) -> bool:
    return len(_LETTER.findall(text)) >= _MIN_LETTERS


def split_for_tts(text: str, max_chars: int = MAX_TTS_CHARS) -> list[str]:
    """Memecah teks per kalimat menjadi potongan <= max_chars."""
    pieces: list[str] = []
    for sentence in split_sentences(text):
        pieces.extend(_break_long(sentence, max_chars))

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + 1 + len(piece) > max_chars:
            chunks.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    if current:
        chunks.append(current)
    return chunks


def _break_long(sentence: str, max_chars: int) -> list[str]:
    if len(sentence) <= max_chars:
        return [sentence]
    parts, buffer = [], ""
    for word in sentence.split(" "):
        if buffer and len(buffer) + 1 + len(word) > max_chars:
            parts.append(buffer)
            buffer = word
        else:
            buffer = f"{buffer} {word}".strip()
    return parts + ([buffer] if buffer else [])
