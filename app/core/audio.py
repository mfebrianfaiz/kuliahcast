"""Pengolahan audio: dekode, normalisasi, pemotongan hening, dan kompresi Opus (via FFmpeg)."""
import subprocess

import numpy as np

TARGET_RMS = 0.1585  # sekitar -16 dBFS
PEAK_LIMIT = 0.95


class AudioError(RuntimeError):
    """FFmpeg gagal memproses audio."""


def _run_ffmpeg(args: list[str], data: bytes) -> bytes:
    result = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", *args],
        input=data,
        capture_output=True,
    )
    if result.returncode != 0:
        raise AudioError(result.stderr.decode(errors="replace")[-300:])
    return result.stdout


def decode_to_pcm(data: bytes, sample_rate: int) -> np.ndarray:
    """Dekode format apa pun menjadi PCM mono float32 pada sample rate tertentu."""
    raw = _run_ffmpeg(
        ["-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", str(sample_rate), "pipe:1"], data
    )
    return np.frombuffer(raw, dtype=np.float32).copy()


def encode_opus(pcm: np.ndarray, sample_rate: int, bitrate_kbps: int) -> bytes:
    return _run_ffmpeg(
        ["-f", "f32le", "-ar", str(sample_rate), "-ac", "1", "-i", "pipe:0",
         "-c:a", "libopus", "-b:a", f"{bitrate_kbps}k", "-application", "voip",
         "-f", "ogg", "pipe:1"],
        pcm.astype(np.float32).tobytes(),
    )


def normalize(pcm: np.ndarray) -> np.ndarray:
    rms = float(np.sqrt(np.mean(pcm**2))) if len(pcm) else 0.0
    peak = float(np.max(np.abs(pcm))) if len(pcm) else 0.0
    if rms < 1e-6 or peak < 1e-6:
        return pcm
    gain = min(TARGET_RMS / rms, PEAK_LIMIT / peak)
    return (pcm * gain).astype(np.float32)


def trim_silence(
    pcm: np.ndarray,
    sample_rate: int,
    frame_ms: int = 20,
    threshold: float = 0.01,
    keep_ms: int = 300,
) -> np.ndarray:
    """Memadatkan hening yang lebih panjang dari keep_ms menjadi keep_ms."""
    frame = sample_rate * frame_ms // 1000
    count = len(pcm) // frame
    if count == 0:
        return pcm
    frames = pcm[: count * frame].reshape(count, frame)
    silent = np.sqrt(np.mean(frames**2, axis=1)) < threshold
    max_run = keep_ms // frame_ms
    keep = np.ones(count, dtype=bool)
    run = 0
    for i, is_silent in enumerate(silent):
        run = run + 1 if is_silent else 0
        keep[i] = (not is_silent) or run <= max_run
    return frames[keep].reshape(-1)
