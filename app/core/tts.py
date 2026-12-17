"""Mesin Text-to-Speech yang bisa diganti lewat antarmuka TTSEngine."""
import asyncio
import logging
import subprocess
import time
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)


class TTSError(RuntimeError):
    """Mesin TTS gagal menghasilkan audio."""


class TTSEngine(Protocol):
    def synthesize(self, text: str, out_path: Path) -> None:
        """Menulis hasil suara ke out_path (format apa pun yang bisa dibaca FFmpeg)."""


class EdgeTTSEngine:
    """Suara Microsoft Edge (butuh internet)."""

    def __init__(self, voice: str):
        self._voice = voice

    def synthesize(self, text: str, out_path: Path) -> None:
        import edge_tts

        try:
            asyncio.run(edge_tts.Communicate(text, self._voice).save(str(out_path)))
        except edge_tts.exceptions.NoAudioReceived as error:
            raise TTSError(
                "Layanan suara tidak mengirim audio. Periksa koneksi internet, "
                "perbarui paket (pip install -U edge-tts), atau coba lagi."
            ) from error
        except Exception as error:
            raise TTSError(f"edge-tts gagal: {error}") from error


class RetryingEngine:
    """Membungkus mesin TTS apa pun dan mengulang bila gagal sementara (mis. jaringan)."""

    def __init__(self, engine: TTSEngine, attempts: int = 3, delay_s: float = 1.5):
        self._engine = engine
        self._attempts = attempts
        self._delay_s = delay_s

    def synthesize(self, text: str, out_path: Path) -> None:
        for attempt in range(1, self._attempts + 1):
            try:
                return self._engine.synthesize(text, out_path)
            except TTSError as error:
                if attempt == self._attempts:
                    raise
                logger.warning("TTS gagal (percobaan %d/%d): %s", attempt, self._attempts, error)
                time.sleep(self._delay_s * attempt)


class EspeakEngine:
    """espeak-ng, berjalan offline. Cocok untuk pengembangan dan pengujian."""

    def __init__(self, voice: str = "id"):
        self._voice = voice

    def synthesize(self, text: str, out_path: Path) -> None:
        result = subprocess.run(
            ["espeak-ng", "-v", self._voice, "-w", str(out_path), text],
            capture_output=True,
        )
        if result.returncode != 0:
            raise TTSError(result.stderr.decode(errors="replace")[-300:])


def create_engine(name: str, voice: str) -> TTSEngine:
    if name == "espeak":
        return EspeakEngine()
    if name == "edge":
        return RetryingEngine(EdgeTTSEngine(voice))
    raise ValueError(f"Mesin TTS tidak dikenal: {name}")
