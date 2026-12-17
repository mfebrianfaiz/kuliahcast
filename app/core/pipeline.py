"""Alur: dokumen -> analisis bab -> (tinjauan pengguna) -> ringkas -> suara -> kompresi -> simpan terenkripsi."""
import logging
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..config import Settings
from .audio import decode_to_pcm, encode_opus, normalize, trim_silence
from .cleaning import clean_text
from .crypto import FileVault
from .extraction import EmptyDocumentError, UnsupportedFormatError, extract_text
from .jobs import ChapterResult, Job, JobStatus
from .segmentation import Chapter, segment_chapters, single_chapter, split_by_words
from .speech_text import is_speakable, prepare_speech_text, split_for_tts
from .summarization import summarize
from .textutils import word_count
from .tts import TTSEngine, TTSError

logger = logging.getLogger(__name__)
BYTES_PER_SAMPLE_WAV = 2  # PCM 16-bit sebagai pembanding ukuran
SPLIT_MODES = ("auto", "words", "single")


class DocumentTooLongError(ValueError):
    """Dokumen melebihi batas jumlah kata."""


class InvalidPlanError(ValueError):
    """Pilihan bab dari pengguna tidak valid."""


USER_ERRORS = (UnsupportedFormatError, EmptyDocumentError, DocumentTooLongError, TTSError)


@dataclass(frozen=True)
class ChapterEdit:
    index: int
    title: str
    include: bool = True
    merge_with_previous: bool = False


def build_plan(source: list[Chapter], edits: list[ChapterEdit]) -> list[Chapter]:
    """Menerapkan pilihan pengguna: ganti judul, buang, atau gabungkan ke bab di atasnya."""
    indexes = [e.index for e in edits]
    if len(set(indexes)) != len(indexes) or any(not 0 <= i < len(source) for i in indexes):
        raise InvalidPlanError("Daftar bab tidak valid.")
    plan: list[Chapter] = []
    for edit in sorted(edits, key=lambda e: e.index):
        if not edit.include:
            continue
        text = source[edit.index].text
        if edit.merge_with_previous and plan:
            plan[-1] = Chapter(plan[-1].title, f"{plan[-1].text} {text}")
        else:
            plan.append(Chapter(edit.title.strip() or source[edit.index].title, text))
    if not plan:
        raise InvalidPlanError("Pilih minimal satu bab.")
    return plan


class Pipeline:
    def __init__(self, settings: Settings, tts: TTSEngine, vault: FileVault):
        self._settings = settings
        self._tts = tts
        self._vault = vault

    # ---- Tahap 1: analisis dokumen ----
    def analyze(self, job: Job, upload_path: Path, mode: str, words: int) -> None:
        self._guarded(job, lambda: self._analyze(job, upload_path, mode, words))

    def _analyze(self, job: Job, upload_path: Path, mode: str, words: int) -> None:
        job.status = JobStatus.ANALYZING
        text = clean_text(extract_text(upload_path))
        if word_count(text) > self._settings.max_words:
            raise DocumentTooLongError(f"Dokumen maksimal {self._settings.max_words} kata.")
        if mode == "single":
            job.source_chapters = single_chapter(text, job.title)
        elif mode == "words":
            job.source_chapters = split_by_words(text, words)
        else:
            job.source_chapters = segment_chapters(text, self._settings.min_chapter_words)
        job.status = JobStatus.REVIEW

    # ---- Tahap 2: terima pilihan pengguna ----
    def prepare(self, job: Job, edits: list[ChapterEdit], title: str | None) -> None:
        plan = build_plan(job.source_chapters, edits)
        scripts = [(c, prepare_speech_text(summarize(c.text, job.ratio))) for c in plan]
        job.planned = [(c, s) for c, s in scripts if is_speakable(s)]
        if not job.planned:
            raise EmptyDocumentError("Tidak ada teks yang bisa dibacakan dari bab yang dipilih.")
        if title and title.strip():
            job.title = title.strip()
        job.status = JobStatus.QUEUED

    # ---- Tahap 3: membuat audio (beberapa bab sekaligus) ----
    def run(self, job: Job) -> None:
        self._guarded(job, lambda: self._run(job))

    def _run(self, job: Job) -> None:
        job.status = JobStatus.RUNNING
        pool = ThreadPoolExecutor(max_workers=self._settings.workers)
        try:
            futures = [
                pool.submit(self._render_chapter, job.id, i, chapter, script)
                for i, (chapter, script) in enumerate(job.planned)
            ]
            for future in as_completed(futures):
                result = future.result()
                job.results[result.index] = result  # bab langsung bisa diputar begitu siap
        finally:
            pool.shutdown(cancel_futures=True)
        job.status = JobStatus.DONE

    def _render_chapter(self, job_id: str, index: int, chapter: Chapter, script: str) -> ChapterResult:
        sample_rate = self._settings.sample_rate
        pcm = trim_silence(normalize(self._synthesize(chapter.title, script)), sample_rate)
        return ChapterResult(
            index=index,
            title=chapter.title,
            words_in=word_count(chapter.text),
            words_out=word_count(script),
            duration_s=round(len(pcm) / sample_rate, 1),
            wav_bytes=len(pcm) * BYTES_PER_SAMPLE_WAV,
            sizes_bytes=self._store_bitrates(job_id, index, pcm),
        )

    def _synthesize(self, title: str, script: str) -> np.ndarray:
        parts = []
        with tempfile.TemporaryDirectory() as tmp:
            for number, piece in enumerate(split_for_tts(script)):
                out_path = Path(tmp) / f"tts{number}.audio"
                try:
                    self._tts.synthesize(piece, out_path)
                except TTSError as error:
                    raise TTSError(f'Bab "{title[:50]}": {error}') from error
                parts.append(decode_to_pcm(out_path.read_bytes(), self._settings.sample_rate))
        return np.concatenate(parts)

    def _store_bitrates(self, job_id: str, index: int, pcm: np.ndarray) -> dict[int, int]:
        job_dir = self._settings.job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        sizes = {}
        for bitrate in self._settings.bitrates_kbps:
            data = encode_opus(pcm, self._settings.sample_rate, bitrate)
            self._vault.write(job_dir / f"ch{index}_{bitrate}.bin", data)
            sizes[bitrate] = len(data)
        return sizes

    @staticmethod
    def _guarded(job: Job, action) -> None:
        try:
            action()
        except USER_ERRORS as error:
            job.status, job.message = JobStatus.FAILED, str(error)
        except Exception:
            logger.exception("Job %s gagal", job.id)
            job.status, job.message = JobStatus.FAILED, "Terjadi kesalahan saat memproses dokumen."
