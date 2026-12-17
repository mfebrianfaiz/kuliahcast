"""Watermark audio tak kasat telinga (spread spectrum) dengan kunci rahasia server.

Pola tiap pendengar diturunkan dari HMAC(kunci_rahasia, id_pendengar), sehingga pihak
lain tidak bisa menghitung atau memalsukan pola tanpa kunci.
"""
import hashlib
import hmac

import numpy as np

BAND_HZ = (300.0, 3400.0)
LISTENER_ID_PATTERN = r"^[A-Za-z0-9_.-]{1,40}$"


class WatermarkError(ValueError):
    """Audio tidak bisa diperiksa (mis. terlalu pendek)."""


class Watermarker:
    def __init__(self, secret: bytes, sample_rate: int, period: int = 1 << 17,
                 strength: float = 0.05, threshold: float = 7.0):
        self._secret = secret
        self._sample_rate = sample_rate
        self._period = period
        self._strength = strength
        self.threshold = threshold
        self._cache: dict[str, np.ndarray] = {}

    @property
    def min_samples(self) -> int:
        return self._period

    def embed(self, pcm: np.ndarray, listener_id: str) -> np.ndarray:
        amplitude = self._strength * float(np.sqrt(np.mean(pcm**2)))
        pattern = np.resize(self._sequence(listener_id), len(pcm))
        return (pcm + amplitude * pattern).astype(np.float32)

    def score(self, pcm: np.ndarray, listener_id: str) -> float:
        if len(pcm) < self._period:
            seconds = self._period / self._sample_rate
            raise WatermarkError(f"Audio terlalu pendek (minimal {seconds:.1f} detik).")
        segment = self._fold(pcm)
        pattern = self._sequence(listener_id)
        spectrum = np.fft.rfft(segment) * np.conj(np.fft.rfft(pattern))
        correlation = np.fft.irfft(spectrum, self._period)
        return float(np.max(np.abs(correlation)) / np.std(correlation))

    def _fold(self, pcm: np.ndarray) -> np.ndarray:
        """Merata-ratakan audio per periode: pola menguat, suara bicara saling meredam."""
        periods = len(pcm) // self._period
        trimmed = pcm[: periods * self._period].astype(np.float64)
        return trimmed.reshape(periods, self._period).mean(axis=0)

    def identify(self, pcm: np.ndarray, candidates: list[str]) -> list[tuple[str, float]]:
        scores = [(c, self.score(pcm, c)) for c in candidates]
        return sorted(scores, key=lambda item: -item[1])

    def is_detected(self, score: float) -> bool:
        return score >= self.threshold

    def _sequence(self, listener_id: str) -> np.ndarray:
        if listener_id not in self._cache:
            self._cache[listener_id] = self._generate(listener_id)
        return self._cache[listener_id]

    def _generate(self, listener_id: str) -> np.ndarray:
        digest = hmac.new(self._secret, listener_id.encode(), hashlib.sha256).digest()
        rng = np.random.default_rng(int.from_bytes(digest[:8], "big"))
        spectrum = np.fft.rfft(rng.standard_normal(self._period))
        freqs = np.fft.rfftfreq(self._period, 1 / self._sample_rate)
        spectrum[(freqs < BAND_HZ[0]) | (freqs > BAND_HZ[1])] = 0
        sequence = np.fft.irfft(spectrum, self._period)
        return sequence / np.std(sequence)
