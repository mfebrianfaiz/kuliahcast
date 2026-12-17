"""Enkripsi file saat disimpan (AES-256-GCM)."""
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_BYTES = 32
NONCE_BYTES = 12


def load_or_create_key(path: Path) -> bytes:
    """Membaca kunci dari file; membuatnya (izin 600) bila belum ada."""
    if path.exists():
        return path.read_bytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = os.urandom(KEY_BYTES)
    path.write_bytes(key)
    path.chmod(0o600)
    return key


class FileVault:
    def __init__(self, key: bytes):
        self._aead = AESGCM(key)

    def seal(self, data: bytes) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, data, None)

    def unseal(self, blob: bytes) -> bytes:
        return self._aead.decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], None)

    def write(self, path: Path, data: bytes) -> None:
        path.write_bytes(self.seal(data))

    def read(self, path: Path) -> bytes:
        return self.unseal(path.read_bytes())
