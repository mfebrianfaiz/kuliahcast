"""Membersihkan teks dokumen: nomor halaman, header/footer berulang, kata terpotong."""
import re
import unicodedata
from collections import Counter

from .textutils import HEADING_MARK

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_PAGE_NUMBER = re.compile(r"^(hal(aman)?\.?\s*)?\d{1,3}$", re.IGNORECASE)
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_HEADING_START = re.compile(rf"^(bab|chapter|bagian|#|{HEADING_MARK})", re.IGNORECASE)
_MAX_HEADER_LENGTH = 60
_MIN_HEADER_REPEATS = 3


def clean_text(raw: str) -> str:
    text = unicodedata.normalize("NFC", raw).replace("\r", "")
    text = _CONTROL_CHARS.sub("", text)
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    repeated = _repeated_short_lines(lines)
    kept = [l for l in lines if not _PAGE_NUMBER.match(l) and l not in repeated]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def _repeated_short_lines(lines: list[str]) -> set[str]:
    counts = Counter(l for l in lines if l and len(l) < _MAX_HEADER_LENGTH)
    return {
        line
        for line, n in counts.items()
        if n >= _MIN_HEADER_REPEATS and not _HEADING_START.match(line)
    }
