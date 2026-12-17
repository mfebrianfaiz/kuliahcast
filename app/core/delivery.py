"""Pengiriman audio: dekripsi, lalu watermark unik per pendengar (disimpan sementara agar cepat)."""
import hashlib
import re
import uuid
from pathlib import Path

from ..config import Settings
from .audio import decode_to_pcm, encode_opus
from .crypto import FileVault
from .watermark import LISTENER_ID_PATTERN, Watermarker

CACHE_DIR_NAME = "cache"


class DeliveryService:
    def __init__(self, settings: Settings, vault: FileVault, watermarker: Watermarker):
        self._settings = settings
        self._vault = vault
        self._watermarker = watermarker

    def chapter_audio(self, job_id: str, index: int, bitrate: int, listener: str | None) -> bytes:
        if bitrate not in self._settings.bitrates_kbps:
            raise ValueError(f"Bitrate harus salah satu dari {self._settings.bitrates_kbps}.")
        job_dir = self._settings.job_dir(job_id)
        source = job_dir / f"ch{index}_{bitrate}.bin"
        if not source.exists():
            raise FileNotFoundError(source.name)
        if not listener:
            return self._vault.read(source)
        if not re.fullmatch(LISTENER_ID_PATTERN, listener):
            raise ValueError("ID pendengar tidak valid.")

        # Nama berkas memakai hash agar tidak bentrok di sistem berkas yang tidak membedakan huruf besar/kecil.
        key = hashlib.sha256(listener.encode()).hexdigest()[:16]
        cached = job_dir / CACHE_DIR_NAME / f"ch{index}_{bitrate}_{key}.bin"
        if cached.exists():
            return self._vault.read(cached)
        marked = self._embed_watermark(self._vault.read(source), bitrate, listener)
        self._store_cache(cached, marked)
        return marked

    def _embed_watermark(self, audio: bytes, bitrate: int, listener: str) -> bytes:
        sample_rate = self._settings.sample_rate
        pcm = self._watermarker.embed(decode_to_pcm(audio, sample_rate), listener)
        return encode_opus(pcm, sample_rate, bitrate)

    def _store_cache(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        self._vault.write(temporary, data)
        temporary.replace(path)  # atomik: pembaca tidak pernah melihat berkas setengah jadi
