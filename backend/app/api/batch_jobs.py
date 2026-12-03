from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.auth import Actor, require_permission
from backend.app.core.config import Settings, get_settings
from backend.app.database.connection import get_db, get_engine
from backend.app.database.models import BatchJob
from backend.app.schemas.analysis import BatchJobCreateRequest, BatchJobOut
from backend.app.services.persistence_service import ensure_dataset_source, log_audit_event, persist_analysis_result
from backend.app.services.pipeline_service import get_orchestrator
from sqlalchemy.orm import sessionmaker

router = APIRouter(prefix="/batch-jobs", tags=["batch-jobs"])


def _run_batch_job_task(job_id: str, processed_dir_str: str, ner_backend: str) -> None:
    from pathlib import Path

    SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False)
    db = SessionLocal()
    try:
        job = db.query(BatchJob).filter(BatchJob.job_id == job_id).first()
        if not job:
            return
        job.status = "running"
        db.commit()

        split_file = Path(processed_dir_str) / f"{job.split_name}.jsonl"
        if not split_file.exists():
            job.status = "failed"
            job.errors = [{"doc_id": "*", "error_category": "MISSING_SPLIT_FILE", "message": str(split_file)}]
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return

        docs = []
        with split_file.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    docs.append(json.loads(line))
                if len(docs) >= job.limit:
                    break

        job.total_documents = len(docs)
        db.commit()

        orch = get_orchestrator()
        src = ensure_dataset_source(db, name="CADECv2")

        errors: list[dict[str, str]] = []
        processed = 0
        failed = 0
        for d in docs:
            try:
                res = orch.analyze(
                    raw_text=d["raw_text"],
                    ner_backend=ner_backend,
                    allow_demo_placeholders=False,
                )
                persist_analysis_result(
                    db=db,
                    raw_text=d["raw_text"],
                    result=res,
                    source_type="cadec_batch",
                    source_doc_key=d["doc_id"],
                    dataset_split=d["split"],
                    board_category=d.get("board_category"),
                    implicit_topic_drug=d.get("implicit_topic_drug"),
                    source_id=src.source_id,
                    batch_job_id=job_id,
                )
                processed += 1
            except Exception as exc:
                failed += 1
                errors.append(
                    {
                        "doc_id": d.get("doc_id", "unknown"),
                        "error_category": type(exc).__name__,
                        "message": str(exc)[:200],
                    }
                )
            job.processed_documents = processed
            job.failed_documents = failed
            job.errors = errors
            db.commit()

        job.status = "completed_with_errors" if failed > 0 else "completed"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


@router.post("", response_model=BatchJobOut, status_code=status.HTTP_202_ACCEPTED)
def create_batch_job(
    req: BatchJobCreateRequest,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(require_permission("batch_jobs")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    job_id = f"job_{uuid.uuid4().hex[:14]}"
    job = BatchJob(
        job_id=job_id,
        dataset_name=req.dataset_name,
        split_name=req.split_name,
        limit=req.limit,
        status="queued",
        created_by=actor.actor_id,
    )
    db.add(job)
    db.commit()
    log_audit_event(
        db,
        actor.actor_id,
        actor.role,
        "CREATE_BATCH_JOB",
        "batch_job",
        job_id,
        {"split": req.split_name, "limit": req.limit},
    )
    background_tasks.add_task(_run_batch_job_task, job_id, str(settings.processed_data_dir), req.ner_backend)
    return _to_out(job)


@router.get("/{job_id}", response_model=BatchJobOut)
def get_batch_job(
    job_id: str,
    actor: Actor = Depends(require_permission("read_analytics")),
    db: Session = Depends(get_db),
):
    job = db.query(BatchJob).filter(BatchJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail={"code": "BATCH_JOB_NOT_FOUND", "message": "Batch job not found."})
    return _to_out(job)


def _to_out(job: BatchJob) -> BatchJobOut:
    return BatchJobOut(
        job_id=job.job_id,
        dataset_name=job.dataset_name,
        split_name=job.split_name,
        limit=job.limit,
        status=job.status,
        total_documents=job.total_documents,
        processed_documents=job.processed_documents,
        failed_documents=job.failed_documents,
        errors=job.errors,
        created_by=job.created_by,
        created_at=job.created_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
    )
