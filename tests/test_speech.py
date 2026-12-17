import pytest

from app.core.speech_text import is_speakable, prepare_speech_text, split_for_tts
from app.core.tts import RetryingEngine, TTSError


def test_prepare_replaces_symbols_and_drops_unknown_characters():
    text = prepare_speech_text("Lead time 517 → 114 jam ☐ turun ≥ 70% & stabil")
    assert "ke" in text and "persen" in text and "dan" in text
    assert "☐" not in text and "→" not in text


def test_is_speakable():
    assert is_speakable("Halo dunia")
    assert not is_speakable("12 34 — ☐")


def test_split_for_tts_respects_limit_and_keeps_all_words():
    text = " ".join(f"Kalimat nomor {i} berisi cukup banyak kata." for i in range(100))
    chunks = split_for_tts(text, max_chars=300)
    assert all(len(c) <= 300 for c in chunks)
    assert " ".join(chunks).split() == text.split()


def test_split_for_tts_breaks_very_long_sentence():
    chunks = split_for_tts("kata " * 500, max_chars=200)
    assert all(len(c) <= 200 for c in chunks) and len(chunks) > 1


class FlakyEngine:
    def __init__(self, failures: int):
        self.calls = 0
        self._failures = failures

    def synthesize(self, text, out_path):
        self.calls += 1
        if self.calls <= self._failures:
            raise TTSError("sementara gagal")


def test_retry_recovers_after_temporary_failures():
    engine = FlakyEngine(failures=2)
    RetryingEngine(engine, attempts=3, delay_s=0).synthesize("x", None)
    assert engine.calls == 3


def test_retry_gives_up_after_attempts():
    engine = FlakyEngine(failures=5)
    with pytest.raises(TTSError):
        RetryingEngine(engine, attempts=3, delay_s=0).synthesize("x", None)
    assert engine.calls == 3


def test_build_plan_applies_user_edits():
    import pytest as _pytest

    from app.core.pipeline import ChapterEdit, InvalidPlanError, build_plan
    from app.core.segmentation import Chapter

    source = [Chapter("A", "satu"), Chapter("B", "dua"), Chapter("C", "tiga")]
    plan = build_plan(source, [
        ChapterEdit(0, "Awal"), ChapterEdit(1, "B", merge_with_previous=True), ChapterEdit(2, "C", include=False),
    ])
    assert [(c.title, c.text) for c in plan] == [("Awal", "satu dua")]
    with _pytest.raises(InvalidPlanError):
        build_plan(source, [ChapterEdit(5, "x")])
    with _pytest.raises(InvalidPlanError):
        build_plan(source, [ChapterEdit(0, "A", include=False)])
