from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.auth import Actor, require_permission
from backend.app.core.config import Settings, get_settings
from backend.app.database.connection import get_db
from backend.app.schemas.analysis import AnalyzeRequest, AnalyzeResponse
from backend.app.services.persistence_service import ensure_dataset_source, log_audit_event, persist_analysis_result
from backend.app.services.pipeline_service import get_orchestrator

router = APIRouter(tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_text(
    req: AnalyzeRequest,
    actor: Actor = Depends(require_permission("analyze")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if len(req.text) > settings.max_text_length:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "TEXT_TOO_LONG",
                "message": f"Text exceeds configured limit of {settings.max_text_length} characters.",
            },
        )

    orchestrator = get_orchestrator()
    try:
        result = orchestrator.analyze(
            raw_text=req.text,
            ner_backend=req.ner_backend,
            allow_demo_placeholders=(req.source_type == "manual_demo"),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_INPUT", "message": str(exc)},
        ) from exc

    src_name = "CADECv2" if req.source_type == "cadec_sample" else "ManualDemo"
    src = ensure_dataset_source(
        db,
        name=src_name,
        version="v4" if src_name == "CADECv2" else "demo-v1",
        licence="CC BY 4.0" if src_name == "CADECv2" else "Research Prototype Demo",
        url_or_doi="https://doi.org/10.25919/3v5b-k950" if src_name == "CADECv2" else "local://manual-demo",
        checksum="cadecv2" if src_name == "CADECv2" else "manual",
    )

    persisted = persist_analysis_result(
        db=db,
        raw_text=req.text,
        result=result,
        source_type=req.source_type,
        source_doc_key=req.source_doc_key,
        language=req.language,
        store_source_text=req.store_source_text,
        source_id=src.source_id,
    )
    log_audit_event(
        db=db,
        actor_id=actor.actor_id,
        actor_role=actor.role,
        action="ANALYZE_DOCUMENT",
        resource_type="analysis_run",
        resource_id=persisted["run_id"],
        details={"source_type": req.source_type, "store_source_text": req.store_source_text},
    )

    persisted["raw_text"] = req.text if req.store_source_text else None
    return persisted
