from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.auth import Actor, require_permission
from backend.app.database.connection import get_db
from backend.app.database.models import AnalysisRun, Assertion, Document, Entity, Relation, Sentence
from backend.app.services.persistence_service import log_audit_event

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{run_id}")
def get_report(
    run_id: str,
    actor: Actor = Depends(require_permission("analyze")),
    db: Session = Depends(get_db),
):
    run = db.query(AnalysisRun).filter(AnalysisRun.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": "Analysis run not found."})

    doc = db.query(Document).filter(Document.document_id == run.document_id).first()
    sents = db.query(Sentence).filter(Sentence.document_id == run.document_id).order_by(Sentence.ordinal).all()
    ents = db.query(Entity).filter(Entity.run_id == run_id).order_by(Entity.start).all()
    rels = db.query(Relation).filter(Relation.run_id == run_id).all()

    ent_map = {e.entity_id: e.local_entity_id for e in ents}
    rel_out = []
    for r in rels:
        ass = db.query(Assertion).filter(Assertion.relation_id == r.relation_id).first()
        rel_out.append(
            {
                "relation_id": r.local_relation_id,
                "db_relation_id": r.relation_id,
                "drug_entity_id": ent_map.get(r.drug_entity_id, r.drug_entity_id),
                "target_entity_id": ent_map.get(r.target_entity_id, r.target_entity_id),
                "drug_text": r.drug_text,
                "target_text": r.target_text,
                "label": r.label,
                "assertion": ass.assertion_label if ass else "UNCERTAIN",
                "assertion_cue": ass.assertion_cue if ass else None,
                "temporal_relation": ass.temporal_label if ass else "UNCLEAR",
                "temporal_evidence": ass.temporal_evidence if ass else None,
                "reported_outcome": ass.outcome_label if ass else "UNKNOWN",
                "outcome_evidence": ass.outcome_evidence if ass else None,
                "score": r.score,
                "evidence_start": r.evidence_start,
                "evidence_end": r.evidence_end,
                "evidence": r.evidence,
                "pairing_rule": r.pairing_rule,
                "rationale": r.rationale,
                "origin": r.origin,
                "model_version": r.model_version,
                "review_state": r.review_state,
            }
        )

    return {
        "run_id": run.run_id,
        "document_id": run.document_id,
        "source_type": doc.source_type if doc else "unknown",
        "source_doc_key": doc.source_doc_key if doc else None,
        "status": run.status,
        "pipeline_version": run.pipeline_version,
        "model_versions": run.model_versions,
        "duration_ms": run.duration_ms,
        "raw_text": doc.raw_text if (doc and doc.store_source_text) else None,
        "sentences": [{"ordinal": s.ordinal, "start": s.start, "end": s.end, "text": s.text} for s in sents],
        "doc_classification": run.doc_classification,
        "entities": [
            {
                "entity_id": e.local_entity_id,
                "text": e.text,
                "label": e.label,
                "native_label": e.native_label,
                "downstream_label": e.label,
                "start": e.start,
                "end": e.end,
                "sentence_ordinal": e.sentence_ordinal,
                "score": e.score,
                "match_source": e.source_type,
                "model_version": e.model_version,
                "origin": e.source_type,
                "normalization": e.normalization,
            }
            for e in ents
        ],
        "relations": rel_out,
        "warnings": [
            "Research-only output; extracted relationships represent patient-reported text associations or rule-based inferences, not medically confirmed causation."
        ],
        "requires_human_review": True,
    }


@router.delete("/{run_id}", status_code=status.HTTP_200_OK)
def delete_demo_report(
    run_id: str,
    actor: Actor = Depends(require_permission("analyze")),
    db: Session = Depends(get_db),
):
    """Allow deletion of user-submitted manual_demo documents per PRD Section 10.3 retention policy."""
    run = db.query(AnalysisRun).filter(AnalysisRun.run_id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": "Analysis run not found."})
    doc = db.query(Document).filter(Document.document_id == run.document_id).first()
    if doc and doc.source_type != "manual_demo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SOURCE_CORPUS_PROTECTED",
                "message": "Only manual_demo submissions may be deleted; source research corpora are protected.",
            },
        )
    if doc:
        db.delete(doc)
        db.commit()
    log_audit_event(db, actor.actor_id, actor.role, "DELETE_DEMO_SUBMISSION", "analysis_run", run_id)
    return {"deleted": True, "run_id": run_id}
