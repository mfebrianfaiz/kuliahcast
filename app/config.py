"""Pengaturan aplikasi. Semua nilai bisa diubah lewat variabel lingkungan KC_*."""
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("KC_DATA_DIR", "data")))
    tts_engine: str = os.getenv("KC_TTS_ENGINE", "edge")  # "edge" atau "espeak"
    tts_voice: str = os.getenv("KC_TTS_VOICE", "id-ID-ArdiNeural")
    sample_rate: int = 24_000
    bitrates_kbps: tuple[int, ...] = (24, 48, 96)
    max_upload_mb: int = 10
    max_words: int = 10_000
    min_chapter_words: int = 40
    workers: int = 3  # jumlah bab yang dibuat bersamaan
    default_summary_ratio: float = 0.4
    watermark_threshold: float = 7.0

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    def job_dir(self, job_id: str) -> Path:
        return self.jobs_dir / job_id
