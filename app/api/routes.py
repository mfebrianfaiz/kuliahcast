"""Endpoint HTTP. Logika bisnis ada di app/core; berkas ini hanya validasi dan routing."""
import re
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, Header, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from ..config import Settings
from ..core.audio import AudioError, decode_to_pcm
from ..core.delivery import DeliveryService
from ..core.extraction import SUPPORTED_SUFFIXES
from ..core.jobs import Job, JobStatus, JobStore
from ..core.pipeline import SPLIT_MODES, ChapterEdit, InvalidPlanError, Pipeline
from ..core.watermark import LISTENER_ID_PATTERN, WatermarkError, Watermarker
from .http_range import audio_response, safe_filename

MIN_RATIO, MAX_RATIO = 0.2, 1.0
MIN_WORDS_PER_PART, MAX_WORDS_PER_PART = 100, 1500
CHUNK_BYTES = 1 << 20


class ChapterEditBody(BaseModel):
    index: int
    title: str = Field(default="", max_length=120)
    include: bool = True
    merge_with_previous: bool = False


class StartBody(BaseModel):
    chapters: list[ChapterEditBody]
    title: str | None = Field(default=None, max_length=120)


@dataclass
class Services:
    settings: Settings
    store: JobStore
    pipeline: Pipeline
    delivery: DeliveryService
    watermarker: Watermarker


def build_router(services: Services) -> APIRouter:
    router = APIRouter(prefix="/api")
    settings = services.settings

    async def read_limited(upload: UploadFile) -> bytes:
        limit = settings.max_upload_mb * 1024 * 1024
        data = bytearray()
        while chunk := await upload.read(CHUNK_BYTES):
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(413, f"Ukuran file maksimal {settings.max_upload_mb} MB.")
        return bytes(data)

    def find_job(job_id: str) -> Job:
        job = services.store.get(job_id)
        if job is None:
            raise HTTPException(404, "Pekerjaan tidak ditemukan.")
        return job

    @router.post("/jobs", status_code=202)
    async def create_job(
        background: BackgroundTasks,
        file: UploadFile = File(...),
        ratio: float = Form(settings.default_summary_ratio),
        mode: str = Form("auto"),
        words: int = Form(450),
    ):
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise HTTPException(400, "Format file harus .txt, .pdf, atau .docx.")
        if not MIN_RATIO <= ratio <= MAX_RATIO:
            raise HTTPException(400, f"Rasio ringkasan harus {MIN_RATIO} sampai {MAX_RATIO}.")
        if mode not in SPLIT_MODES:
            raise HTTPException(400, f"Mode pembagian harus salah satu dari {SPLIT_MODES}.")
        if not MIN_WORDS_PER_PART <= words <= MAX_WORDS_PER_PART:
            raise HTTPException(400, f"Jumlah kata per bagian harus {MIN_WORDS_PER_PART} sampai {MAX_WORDS_PER_PART}.")

        data = await read_limited(file)
        title = safe_filename(Path(file.filename).stem)
        job = services.store.create(title=title, ratio=ratio)
        job_dir = settings.job_dir(job.id)
        job_dir.mkdir(parents=True, exist_ok=True)
        upload_path = job_dir / f"upload{suffix}"
        upload_path.write_bytes(data)
        background.add_task(services.pipeline.analyze, job, upload_path, mode, words)
        return {"id": job.id}

    @router.get("/jobs/{job_id}")
    def get_job(job_id: str):
        return {**find_job(job_id).to_dict(), "bitrates": list(settings.bitrates_kbps)}

    @router.post("/jobs/{job_id}/start", status_code=202)
    def start_job(job_id: str, body: StartBody, background: BackgroundTasks):
        job = find_job(job_id)
        if job.status is not JobStatus.REVIEW:
            raise HTTPException(409, "Dokumen belum siap ditinjau atau sudah dimulai.")
        edits = [ChapterEdit(**c.model_dump()) for c in body.chapters]
        try:
            services.pipeline.prepare(job, edits, body.title)
        except ValueError as error:  # InvalidPlanError dan EmptyDocumentError
            raise HTTPException(400, str(error))
        background.add_task(services.pipeline.run, job)
        return {"id": job.id}

    @router.get("/jobs/{job_id}/chapters/{index}/audio")
    @router.get("/jobs/{job_id}/chapters/{index}/audio/{display_name}")
    def get_audio(
        job_id: str,
        index: int,
        display_name: str | None = None,  # hanya agar URL berakhir dengan nama berkas
        bitrate: int = Query(48),
        listener: str | None = Query(None, pattern=LISTENER_ID_PATTERN),
        download: bool = Query(False),
        range_header: str | None = Header(None, alias="range"),
    ):
        job = find_job(job_id)
        result = job.results.get(index)
        if result is None:
            raise HTTPException(404, "Bab belum siap atau tidak ditemukan.")
        try:
            audio = services.delivery.chapter_audio(job_id, index, bitrate, listener)
        except ValueError as error:
            raise HTTPException(400, str(error))
        filename = safe_filename(f"{job.title} - {index + 1:02d} {result.title}") + ".ogg"
        return audio_response(audio, range_header, "audio/ogg", filename, attachment=download)

    @router.post("/watermark/detect")
    async def detect_watermark(file: UploadFile = File(...), candidates: str = Form(...)):
        ids = [c.strip() for c in candidates.split(",") if c.strip()]
        if not ids or any(re.fullmatch(LISTENER_ID_PATTERN, c) is None for c in ids):
            raise HTTPException(400, "Daftar ID kandidat tidak valid.")
        try:
            pcm = decode_to_pcm(await read_limited(file), settings.sample_rate)
            ranked = services.watermarker.identify(pcm, ids)
        except (AudioError, WatermarkError) as error:
            raise HTTPException(400, str(error))
        return [
            {"id": who, "score": round(score, 1), "detected": services.watermarker.is_detected(score)}
            for who, score in ranked
        ]

    return router
