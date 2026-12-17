import numpy as np
import pytest
from cryptography.exceptions import InvalidTag

from app.core.audio import decode_to_pcm, encode_opus, normalize, trim_silence
from app.core.crypto import FileVault
from app.core.watermark import WatermarkError, Watermarker

SR = 24_000


@pytest.fixture
def watermarker() -> Watermarker:
    return Watermarker(b"secret-key", SR)


def test_normalize_reaches_target_rms():
    quiet_sine = 0.02 * np.sin(2 * np.pi * 220 * np.arange(SR) / SR).astype(np.float32)
    assert abs(np.sqrt(np.mean(normalize(quiet_sine) ** 2)) - 0.1585) < 0.005


def test_normalize_never_exceeds_peak_limit(speech):
    assert np.max(np.abs(normalize(speech * 0.1))) <= 0.951


def test_trim_silence_shortens_long_pauses(speech):
    padded = np.concatenate([speech[:SR], np.zeros(3 * SR, np.float32), speech[:SR]])
    assert len(trim_silence(padded, SR)) < len(padded) - 2 * SR


def test_vault_roundtrip_and_tamper_detection(tmp_path):
    vault = FileVault(b"k" * 32)
    path = tmp_path / "a.bin"
    vault.write(path, b"data rahasia")
    assert vault.read(path) == b"data rahasia"
    path.write_bytes(path.read_bytes()[:-1] + b"x")
    with pytest.raises(InvalidTag):
        vault.read(path)


def test_watermark_identifies_owner(speech, watermarker):
    marked = watermarker.embed(speech, "budi")
    ranked = watermarker.identify(marked, ["sari", "budi", "andi"])
    assert ranked[0][0] == "budi"
    assert watermarker.is_detected(ranked[0][1])
    assert not watermarker.is_detected(ranked[1][1])


def test_watermark_survives_opus_48kbps(speech, watermarker):
    marked = watermarker.embed(speech, "budi")
    decoded = decode_to_pcm(encode_opus(marked, SR, 48), SR)
    assert watermarker.is_detected(watermarker.score(decoded, "budi"))


def test_no_false_positive_on_unmarked_audio(speech, watermarker):
    scores = [watermarker.score(speech, f"user{i}") for i in range(100)]
    assert max(scores) < watermarker.threshold


def test_pattern_depends_on_secret(speech):
    marked = Watermarker(b"kunci-A", SR).embed(speech, "budi")
    assert not Watermarker(b"kunci-B", SR).is_detected(Watermarker(b"kunci-B", SR).score(marked, "budi"))


def test_short_audio_is_rejected(watermarker):
    with pytest.raises(WatermarkError):
        watermarker.score(np.zeros(1000, np.float32), "budi")
