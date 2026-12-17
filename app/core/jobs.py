"""Model dan penyimpanan status pekerjaan (job) di memori."""
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from threading import Lock

from .segmentation import Chapter
from .textutils import word_count

PREVIEW_CHARS = 180


class JobStatus(str, Enum):
    ANALYZING = "analyzing"  # membaca dan membagi dokumen
    REVIEW = "review"        # menunggu pengguna memeriksa daftar bab
    QUEUED = "queued"
    RUNNING = "running"      # membuat audio
    DONE = "done"
    FAILED = "failed"


@dataclass
class ChapterResult:
    index: int
    title: str
    words_in: int
    words_out: int
    duration_s: float
    wav_bytes: int
    sizes_bytes: dict[int, int]  # bitrate kbps -> ukuran file


@dataclass
class Job:
    id: str
    title: str = ""
    ratio: float = 0.4
    status: JobStatus = JobStatus.ANALYZING
    message: str = ""
    source_chapters: list[Chapter] = field(default_factory=list)  # hasil analisis (untuk ditinjau)
    planned: list[tuple[Chapter, str]] = field(default_factory=list)  # (bab, naskah) yang akan dibuat
    results: dict[int, ChapterResult] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return len(self.planned)

    @property
    def done(self) -> int:
        return len(self.results)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "ratio": self.ratio,
            "status": self.status.value,
            "message": self.message,
            "total": self.total,
            "done": self.done,
            "outline": [
                {"index": i, "title": c.title, "words": word_count(c.text), "preview": c.text[:PREVIEW_CHARS]}
                for i, c in enumerate(self.source_chapters)
            ],
            "chapters": [self._chapter_state(i, chapter.title) for i, (chapter, _) in enumerate(self.planned)],
        }

    def _chapter_state(self, index: int, title: str) -> dict:
        result = self.results.get(index)
        if result is None:
            return {"index": index, "title": title, "state": "pending"}
        return {**asdict(result), "state": "ready"}


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = Lock()

    def create(self, title: str = "", ratio: float = 0.4) -> Job:
        job = Job(id=uuid.uuid4().hex, title=title, ratio=ratio)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)
