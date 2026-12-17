"""Ringkasan ekstraktif: pilih kalimat dengan kata paling sering muncul."""
import re
from collections import Counter

from .textutils import split_sentences, word_count

_TOKEN = re.compile(r"[^\W\d_]{4,}")
_MIN_SENTENCE_WORDS = 5
_MIN_SENTENCES_KEPT = 3
_STOPWORDS = frozenset(
    "yang dengan untuk dari pada dalam adalah ini itu atau juga dapat akan sebagai "
    "oleh karena para telah sudah lebih serta antara agar bahwa mereka kita "
    "kami saya anda hanya tetapi namun sehingga yaitu yakni dimana tersebut".split()
)


def summarize(text: str, ratio: float) -> str:
    sentences = [s for s in split_sentences(text) if word_count(s) >= _MIN_SENTENCE_WORDS]
    if ratio >= 1 or len(sentences) <= _MIN_SENTENCES_KEPT:
        return text.strip()
    frequency = Counter(w for w in _tokens(text) if w not in _STOPWORDS)
    scored = [(i, _score(s, frequency)) for i, s in enumerate(sentences)]
    keep = max(_MIN_SENTENCES_KEPT, round(len(sentences) * ratio))
    best = sorted(sorted(scored, key=lambda item: -item[1])[:keep])
    return " ".join(sentences[i] for i, _ in best)


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _score(sentence: str, frequency: Counter) -> float:
    tokens = _tokens(sentence)
    return sum(frequency[t] for t in tokens) / (len(tokens) or 1)


def top_keywords(text: str, count: int = 3, min_length: int = 5) -> list[str]:
    """Kata penting (bukan stopword) yang paling sering muncul; dipakai untuk judul otomatis."""
    frequency = Counter(w for w in _tokens(text) if len(w) >= min_length and w not in _STOPWORDS)
    return [word for word, _ in frequency.most_common(count)]
