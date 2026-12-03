from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.core.auth import Actor, require_permission
from backend.app.database.connection import get_db
from backend.app.database.models import AnalysisRun, Assertion, Document, Relation, Review
from backend.app.schemas.review import ReviewCreateRequest, ReviewQueueItemOut, ReviewRecordOut
from backend.app.services.persistence_service import log_audit_event

router = APIRouter(prefix="/reviews", tags=["reviews"])


def _review_to_out(r: Review) -> ReviewRecordOut:
    return ReviewRecordOut(
        review_id=r.review_id,
        relation_id=r.relation_id,
        reviewer_id=r.reviewer_id,
        decision=r.decision,
        original_label=r.original_label,
        original_assertion=r.original_assertion,
        corrected_label=r.corrected_label,
        corrected_assertion=r.corrected_assertion,
        corrected_temporal=r.corrected_temporal,
        corrected_outcome=r.corrected_outcome,
        notes=r.notes,
        created_at=r.created_at.isoformat(),
    )


@router.get("/queue")
def get_review_queue(
    review_state: str | None = Query(default="PENDING"),
    label: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: Actor = Depends(require_permission("review")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Relation, Assertion, Document, AnalysisRun)
        .join(Assertion, Assertion.relation_id == Relation.relation_id)
        .join(Document, Document.document_id == Relation.document_id)
        .join(AnalysisRun, AnalysisRun.run_id == Relation.run_id)
    )
    if review_state and review_state != "ALL":
        q = q.filter(Relation.review_state == review_state)
    if label:
        q = q.filter(Relation.label == label)

    total = q.count()
    rows = q.order_by(AnalysisRun.created_at.desc()).offset(offset).limit(limit).all()
    items: list[ReviewQueueItemOut] = []
    for rel, ass, doc, run in rows:
        latest = (
            db.query(Review)
            .filter(Review.relation_id == rel.relation_id)
            .order_by(Review.created_at.desc())
            .first()
        )
        items.append(
            ReviewQueueItemOut(
                relation_id=rel.relation_id,
                run_id=run.run_id,
                document_id=doc.document_id,
                source_doc_key=doc.source_doc_key,
                source_type=doc.source_type,
                drug_text=rel.drug_text,
                target_text=rel.target_text,
                predicted_label=rel.label,
                predicted_assertion=ass.assertion_label,
                temporal_relation=ass.temporal_label,
                reported_outcome=ass.outcome_label,
                score=rel.score,
                evidence=rel.evidence,
                model_version=rel.model_version,
                origin=rel.origin,
                review_state=rel.review_state,
                latest_review=_review_to_out(latest) if latest else None,
            )
        )
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.post("", response_model=ReviewRecordOut)
def submit_review(
    req: ReviewCreateRequest,
    actor: Actor = Depends(require_permission("review")),
    db: Session = Depends(get_db),
):
    rel = db.query(Relation).filter(Relation.relation_id == req.relation_id).first()
    if not rel:
        raise HTTPException(status_code=404, detail={"code": "RELATION_NOT_FOUND", "message": "Relation not found."})

    ass = db.query(Assertion).filter(Assertion.relation_id == rel.relation_id).first()
    orig_assertion = ass.assertion_label if ass else "UNCERTAIN"

    # Store reviewer decision WITHOUT overwriting rel.label or ass.assertion_label (immutable original prediction!)
    review = Review(
        review_id=str(uuid.uuid4()),
        relation_id=rel.relation_id,
        reviewer_id=actor.actor_id,
        decision=req.decision,
        original_label=rel.label,
        original_assertion=orig_assertion,
        corrected_label=req.corrected_label,
        corrected_assertion=req.corrected_assertion,
        corrected_temporal=req.corrected_temporal,
        corrected_outcome=req.corrected_outcome,
        notes=req.notes,
    )
    db.add(review)

    if req.decision == "ACCEPT":
        rel.review_state = "ACCEPTED"
    elif req.decision == "REJECT":
        rel.review_state = "REJECTED"
    else:
        rel.review_state = "CORRECTED"

    db.commit()
    db.refresh(review)

    log_audit_event(
        db,
        actor.actor_id,
        actor.role,
        f"REVIEW_{req.decision}",
        "relation",
        rel.relation_id,
        {
            "original_label": rel.label,
            "corrected_label": req.corrected_label,
            "original_assertion": orig_assertion,
            "corrected_assertion": req.corrected_assertion,
        },
    )
    return _review_to_out(review)


@router.get("/{relation_id}/history")
def get_review_history(
    relation_id: str,
    actor: Actor = Depends(require_permission("review")),
    db: Session = Depends(get_db),
):
    revs = (
        db.query(Review)
        .filter(Review.relation_id == relation_id)
        .order_by(Review.created_at.desc())
        .all()
    )
    return {"relation_id": relation_id, "reviews": [_review_to_out(r) for r in revs]}
