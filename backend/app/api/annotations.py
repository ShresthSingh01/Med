from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.auth import Actor, require_permission
from backend.app.core.config import Settings, get_settings
from backend.app.database.connection import get_db
from backend.app.database.models import AnnotationAdjudication, BlindAnnotationSubmission, BlindAnnotationTask
from backend.app.schemas.review import AdjudicationRequest, BlindSubmissionRequest, BlindTaskSeedRequest
from backend.app.services.analytics_service import compute_blind_annotation_iaa
from backend.app.services.persistence_service import log_audit_event

router = APIRouter(prefix="/annotations", tags=["annotations"])

LABEL_DEFINITIONS = {
    "TREATMENT_FOR": "Text states the medicine is taken/prescribed to treat the condition or symptom.",
    "PATIENT_REPORTED_ASSOCIATION": "Patient attributes or associates the symptom with the medicine (not verified medical causality).",
    "NO_RELATION": "Entities co-occur in the post without a treatment or attribution link.",
    "UNCERTAIN": "Text is ambiguous, hypothetical, or lacks enough evidence for a confident relation.",
}


def _sync_reviewed_file(db: Session, settings: Settings) -> None:
    """Persist adjudicated records (medisense_reviewed_v1) excluding test-split items from training sets."""
    settings.curated_data_dir.mkdir(parents=True, exist_ok=True)
    adjudications = db.query(AnnotationAdjudication).all()
    iaa = compute_blind_annotation_iaa(db)

    records = []
    for adj in adjudications:
        t = db.query(BlindAnnotationTask).filter(BlindAnnotationTask.task_id == adj.task_id).first()
        if not t:
            continue
        records.append(
            {
                "task_id": t.task_id,
                "doc_id": t.doc_id,
                "dataset_split": t.dataset_split,
                "eligible_for_training": t.dataset_split != "test",
                "drug_text": t.drug_text,
                "target_text": t.target_text,
                "relation_label": adj.relation_label,
                "assertion_label": adj.assertion_label,
                "temporal_label": adj.temporal_label,
                "outcome_label": adj.outcome_label,
                "evidence_start": adj.evidence_start,
                "evidence_end": adj.evidence_end,
                "evidence_text": adj.evidence_text,
                "adjudicator_id": adj.adjudicator_id,
                "dataset_version": adj.dataset_version,
            }
        )

    payload = {
        "dataset_version": "medisense_reviewed_v1",
        "origin": "human_reviewed",
        "iaa_cohens_kappa": iaa["relation_cohens_kappa"],
        "assertion_cohens_kappa": iaa["assertion_cohens_kappa"],
        "dual_annotated_count": iaa["dual_annotated_count"],
        "note": "Independently blind-annotated and adjudicated records; test-split items are excluded from training/tuning.",
        "records": records,
    }
    (settings.curated_data_dir / "medisense_reviewed_v1.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


@router.get("/definitions")
def get_label_definitions(actor: Actor = Depends(require_permission("blind_annotate"))):
    return {"label_definitions": LABEL_DEFINITIONS}


@router.post("/seed", status_code=status.HTTP_201_CREATED)
def seed_blind_tasks(
    req: BlindTaskSeedRequest,
    actor: Actor = Depends(require_permission("adjudicate")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Create blind annotation tasks from processed CADECv2 docs (without model predictions)."""
    split_file = settings.processed_data_dir / f"{req.split_name}.jsonl"
    if not split_file.exists():
        raise HTTPException(status_code=404, detail={"code": "SPLIT_NOT_FOUND", "message": f"Missing {split_file}"})

    created = 0
    with split_file.open(encoding="utf-8") as f:
        for line in f:
            if created >= req.limit:
                break
            if not line.strip():
                continue
            doc = json.loads(line)
            drugs = [e for e in doc["entities"] if e["native_label"] == "Drug"]
            targets = [e for e in doc["entities"] if e["native_label"] in ("ADR", "Disease", "Symptom")]
            if not drugs or not targets:
                continue

            d_ent, t_ent = drugs[0], targets[0]
            existing = (
                db.query(BlindAnnotationTask)
                .filter(
                    BlindAnnotationTask.doc_id == doc["doc_id"],
                    BlindAnnotationTask.drug_start == d_ent["start"],
                    BlindAnnotationTask.target_start == t_ent["start"],
                )
                .first()
            )
            if existing:
                continue

            db.add(
                BlindAnnotationTask(
                    task_id=f"bt_{uuid.uuid4().hex[:12]}",
                    doc_id=doc["doc_id"],
                    dataset_split=doc["split"],
                    raw_text=doc["raw_text"],
                    drug_text=d_ent["text"],
                    drug_start=d_ent["start"],
                    drug_end=d_ent["end"],
                    target_text=t_ent["text"],
                    target_start=t_ent["start"],
                    target_end=t_ent["end"],
                    status="OPEN",
                )
            )
            created += 1

    db.commit()
    log_audit_event(db, actor.actor_id, actor.role, "SEED_BLIND_TASKS", "blind_annotation", req.split_name, {"created": created})
    return {"created": created, "split_name": req.split_name}


@router.get("/tasks")
def list_blind_tasks(
    blind: bool = Query(default=True, description="Hide model predictions & sibling submissions during independent annotation"),
    actor: Actor = Depends(require_permission("blind_annotate")),
    db: Session = Depends(get_db),
):
    tasks = db.query(BlindAnnotationTask).order_by(BlindAnnotationTask.created_at.desc()).all()
    out = []
    for t in tasks:
        # Strict blind mode: NEVER include model predictions or other annotators' choices
        item = {
            "task_id": t.task_id,
            "doc_id": t.doc_id,
            "dataset_split": t.dataset_split,
            "raw_text": t.raw_text,
            "drug_text": t.drug_text,
            "drug_start": t.drug_start,
            "drug_end": t.drug_end,
            "target_text": t.target_text,
            "target_start": t.target_start,
            "target_end": t.target_end,
            "status": t.status,
            "submission_count": len(t.submissions),
            "blind_mode": blind,
        }
        if not blind and actor.role == "admin":
            item["submissions"] = [
                {
                    "submission_id": s.submission_id,
                    "annotator_id": s.annotator_id,
                    "relation_label": s.relation_label,
                    "assertion_label": s.assertion_label,
                    "temporal_label": s.temporal_label,
                    "outcome_label": s.outcome_label,
                    "evidence_text": s.evidence_text,
                    "notes": s.notes,
                }
                for s in t.submissions
            ]
            if t.adjudication:
                item["adjudication"] = {
                    "adjudicator_id": t.adjudication.adjudicator_id,
                    "relation_label": t.adjudication.relation_label,
                    "assertion_label": t.adjudication.assertion_label,
                    "temporal_label": t.adjudication.temporal_label,
                    "outcome_label": t.adjudication.outcome_label,
                    "evidence_text": t.adjudication.evidence_text,
                    "dataset_version": t.adjudication.dataset_version,
                }
        out.append(item)
    return {"tasks": out, "label_definitions": LABEL_DEFINITIONS}


@router.post("/tasks/{task_id}/submit", status_code=status.HTTP_201_CREATED)
def submit_blind_annotation(
    task_id: str,
    req: BlindSubmissionRequest,
    actor: Actor = Depends(require_permission("blind_annotate")),
    db: Session = Depends(get_db),
):
    task = db.query(BlindAnnotationTask).filter(BlindAnnotationTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "message": "Blind annotation task not found."})
    if req.evidence_end > len(task.raw_text) or req.evidence_start >= req.evidence_end:
        raise HTTPException(status_code=422, detail={"code": "INVALID_EVIDENCE_OFFSETS", "message": "Evidence offsets out of bounds."})

    annotator_id = req.annotator_alias or actor.actor_id
    existing = (
        db.query(BlindAnnotationSubmission)
        .filter(BlindAnnotationSubmission.task_id == task_id, BlindAnnotationSubmission.annotator_id == annotator_id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_ANNOTATOR", "message": f"Annotator '{annotator_id}' already submitted for this task."},
        )

    ev_text = task.raw_text[req.evidence_start : req.evidence_end]
    sub = BlindAnnotationSubmission(
        submission_id=str(uuid.uuid4()),
        task_id=task_id,
        annotator_id=annotator_id,
        relation_label=req.relation_label,
        assertion_label=req.assertion_label,
        temporal_label=req.temporal_label,
        outcome_label=req.outcome_label,
        evidence_start=req.evidence_start,
        evidence_end=req.evidence_end,
        evidence_text=ev_text,
        notes=req.notes,
    )
    db.add(sub)
    db.flush()

    if len(task.submissions) >= 2 and task.status == "OPEN":
        task.status = "NEEDS_ADJUDICATION"

    db.commit()
    log_audit_event(db, actor.actor_id, actor.role, "BLIND_ANNOTATION_SUBMIT", "blind_task", task_id, {"annotator": annotator_id})
    return {"submission_id": sub.submission_id, "task_id": task_id, "annotator_id": annotator_id, "task_status": task.status}


@router.post("/tasks/{task_id}/adjudicate")
def adjudicate_task(
    task_id: str,
    req: AdjudicationRequest,
    actor: Actor = Depends(require_permission("adjudicate")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    task = db.query(BlindAnnotationTask).filter(BlindAnnotationTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "message": "Blind annotation task not found."})
    if req.evidence_end > len(task.raw_text) or req.evidence_start >= req.evidence_end:
        raise HTTPException(status_code=422, detail={"code": "INVALID_EVIDENCE_OFFSETS", "message": "Evidence offsets out of bounds."})

    ev_text = task.raw_text[req.evidence_start : req.evidence_end]
    adj = db.query(AnnotationAdjudication).filter(AnnotationAdjudication.task_id == task_id).first()
    if adj:
        adj.adjudicator_id = actor.actor_id
        adj.relation_label = req.relation_label
        adj.assertion_label = req.assertion_label
        adj.temporal_label = req.temporal_label
        adj.outcome_label = req.outcome_label
        adj.evidence_start = req.evidence_start
        adj.evidence_end = req.evidence_end
        adj.evidence_text = ev_text
        adj.adjudication_notes = req.adjudication_notes
    else:
        adj = AnnotationAdjudication(
            adjudication_id=str(uuid.uuid4()),
            task_id=task_id,
            adjudicator_id=actor.actor_id,
            dataset_version="medisense_reviewed_v1",
            relation_label=req.relation_label,
            assertion_label=req.assertion_label,
            temporal_label=req.temporal_label,
            outcome_label=req.outcome_label,
            evidence_start=req.evidence_start,
            evidence_end=req.evidence_end,
            evidence_text=ev_text,
            adjudication_notes=req.adjudication_notes,
        )
        db.add(adj)

    task.status = "ADJUDICATED"
    db.commit()
    _sync_reviewed_file(db, settings)
    log_audit_event(db, actor.actor_id, actor.role, "ADJUDICATE_TASK", "blind_task", task_id, {"dataset_version": "medisense_reviewed_v1"})
    return {
        "adjudication_id": adj.adjudication_id,
        "task_id": task_id,
        "dataset_version": adj.dataset_version,
        "eligible_for_training": task.dataset_split != "test",
    }


@router.get("/iaa")
def get_iaa(
    actor: Actor = Depends(require_permission("blind_annotate")),
    db: Session = Depends(get_db),
):
    return compute_blind_annotation_iaa(db)
