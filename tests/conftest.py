import io
import wave
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

SAMPLE_RATE = 24_000


def make_speech(seconds: float, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Sinyal mirip suara (harmonik + formant + modulasi suku kata) untuk pengujian."""
    t = np.arange(int(seconds * sample_rate)) / sample_rate
    f0 = 110 + 25 * np.sin(2 * np.pi * 0.7 * t)
    phase = 2 * np.pi * np.cumsum(f0) / sample_rate
    signal = np.zeros_like(t)
    for h in range(1, 26):
        f = h * f0
        gain = (np.exp(-(((f - 700) / 300) ** 2)) + 0.7 * np.exp(-(((f - 1500) / 400) ** 2))
                + 0.4 * np.exp(-(((f - 2600) / 500) ** 2)))
        signal += gain * np.sin(h * phase) / h**0.3
    envelope = np.maximum(0, np.sin(2 * np.pi * 3.5 * t) + 0.3)
    rng = np.random.default_rng(1)
    speech = 0.3 * signal * envelope + 0.01 * rng.standard_normal(len(t))
    return (speech * (0.1585 / np.sqrt(np.mean(speech**2)))).astype(np.float32)


class FakeTTS:
    """Pengganti TTS: menulis WAV sintetis sepanjang 7 detik (cukup untuk uji watermark)."""

    def synthesize(self, text: str, out_path: Path) -> None:
        pcm16 = (make_speech(7.0) * 32767).astype(np.int16)
        with wave.open(str(out_path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(pcm16.tobytes())


@pytest.fixture
def speech() -> np.ndarray:
    return make_speech(14.0)


@pytest.fixture
def client(tmp_path) -> TestClient:
    settings = Settings(data_dir=tmp_path, min_chapter_words=0)
    return TestClient(create_app(settings, tts=FakeTTS()))
