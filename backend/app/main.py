from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api import analytics, analyze, annotations, auth, batch_jobs, models, reports, reviews, samples
from backend.app.core.config import get_settings
from backend.app.database.connection import Base, get_engine, init_db_engine
from backend.app.services.pipeline_service import get_orchestrator

logger = logging.getLogger("medisense.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db_engine(settings.database_url)
    # Create tables if running in lightweight local/sqlite dev; PostgreSQL uses Alembic migrations primarily.
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=get_engine())
    get_orchestrator()
    logger.info("MediSense AI startup complete (env=%s, log_raw_text=%s)", settings.medisense_env, settings.log_raw_text)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MediSense AI API",
        version="0.1.0",
        description="Context-aware extraction and analysis of patient-reported adverse drug events (Research Prototype).",
        lifespan=lifespan,
    )

    origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_and_safe_logging(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        try:
            response = await call_next(request)
        except Exception as exc:
            # Never log raw request body / patient text (FR-14, Section 13.1)
            logger.exception("Unhandled error request_id=%s path=%s err=%s", req_id, request.url.path, type(exc).__name__)
            return JSONResponse(
                status_code=500,
                content={"detail": {"code": "INTERNAL_ERROR", "message": "Internal server error", "request_id": req_id}},
                headers={"X-Request-ID": req_id},
            )
        response.headers["X-Request-ID"] = req_id
        logger.info("request_id=%s method=%s path=%s status=%s", req_id, request.method, request.url.path, response.status_code)
        return response

    @app.get("/api/v1/health")
    def health():
        orch = get_orchestrator()
        return {
            "status": "ok",
            "pipeline_version": "0.1.0",
            "active_ner": orch.active_ner_version,
            "research_notice": "Research prototype only; does not diagnose or establish medical causality.",
        }

    for router in (
        auth.router,
        analyze.router,
        batch_jobs.router,
        reports.router,
        analytics.router,
        models.router,
        reviews.router,
        annotations.router,
        samples.router,
    ):
        app.include_router(router, prefix="/api/v1")

    return app


app = create_app()
