"""Titik masuk aplikasi.  Jalankan: uvicorn app.main:create_app --factory"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api.routes import Services, build_router
from .config import Settings
from .core.crypto import FileVault, load_or_create_key
from .core.delivery import DeliveryService
from .core.jobs import JobStore
from .core.pipeline import Pipeline
from .core.tts import TTSEngine, create_engine
from .core.watermark import Watermarker

STATIC_DIR = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None, tts: TTSEngine | None = None) -> FastAPI:
    settings = settings or Settings()
    settings.jobs_dir.mkdir(parents=True, exist_ok=True)

    vault = FileVault(load_or_create_key(settings.data_dir / "vault.key"))
    watermarker = Watermarker(
        load_or_create_key(settings.data_dir / "watermark.key"),
        settings.sample_rate,
        threshold=settings.watermark_threshold,
    )
    engine = tts or create_engine(settings.tts_engine, settings.tts_voice)

    services = Services(
        settings=settings,
        store=JobStore(),
        pipeline=Pipeline(settings, engine, vault),
        delivery=DeliveryService(settings, vault, watermarker),
        watermarker=watermarker,
    )
    app = FastAPI(title="KuliahCast")
    app.include_router(build_router(services))
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app
