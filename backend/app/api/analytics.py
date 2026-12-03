from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from backend.app.core.auth import Actor, require_permission
from backend.app.database.connection import get_db
from backend.app.database.models import Assertion, Document, Relation
from backend.app.services.analytics_service import compute_analytics_summary, compute_graph_relations
from backend.app.services.persistence_service import log_audit_event

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary(
    source_type: str | None = Query(default=None),
    model_version: str | None = Query(default=None),
    actor: Actor = Depends(require_permission("read_analytics")),
    db: Session = Depends(get_db),
):
    return compute_analytics_summary(db, source_type=source_type, model_version=model_version)


@router.get("/relations")
def analytics_relations(
    include_unreviewed: bool = Query(default=False),
    include_uncertain: bool = Query(default=False),
    include_rejected: bool = Query(default=False),
    relation_label: str | None = Query(default=None),
    actor: Actor = Depends(require_permission("read_analytics")),
    db: Session = Depends(get_db),
):
    return compute_graph_relations(
        db,
        include_unreviewed=include_unreviewed,
        include_uncertain=include_uncertain,
        include_rejected=include_rejected,
        relation_label=relation_label,
    )


@router.get("/export")
def export_analytics(
    format: str = Query(default="json", pattern="^(json|csv)$"),
    include_raw_text: bool = Query(default=False),
    actor: Actor = Depends(require_permission("export_aggregate")),
    db: Session = Depends(get_db),
):
    if include_raw_text:
        # Enforce stricter admin permission for raw text export (FR-13)
        require_permission("export_raw_text")(actor)

    rows = (
        db.query(Relation, Assertion, Document)
        .join(Assertion, Assertion.relation_id == Relation.relation_id)
        .join(Document, Document.document_id == Relation.document_id)
        .all()
    )
    records = []
    for rel, ass, doc in rows:
        item = {
            "relation_id": rel.relation_id,
            "source_doc_key": doc.source_doc_key,
            "source_type": doc.source_type,
            "dataset_split": doc.dataset_split,
            "drug": rel.drug_text,
            "target": rel.target_text,
            "relation_label": rel.label,
            "assertion": ass.assertion_label,
            "temporal_relation": ass.temporal_label,
            "reported_outcome": ass.outcome_label,
            "review_state": rel.review_state,
            "model_version": rel.model_version,
            "origin": rel.origin,
        }
        if include_raw_text:
            item["evidence"] = rel.evidence
        records.append(item)

    log_audit_event(
        db,
        actor.actor_id,
        actor.role,
        "EXPORT_ANALYTICS",
        "analytics",
        format,
        {"include_raw_text": include_raw_text, "row_count": len(records)},
    )

    provenance = {
        "dataset": "CADECv2 (CSIRO, DOI 10.25919/3v5b-k950) + MediSense Research Runs",
        "licence": "CC BY 4.0 for CADECv2-derived counts; raw text omitted by default",
        "disclaimer": "Patient-reported text associations only; not established medical causality.",
    }

    if format == "csv":
        buf = io.StringIO()
        buf.write(f"# Provenance: {provenance['dataset']} | Licence: {provenance['licence']}\n")
        fieldnames = list(records[0].keys()) if records else [
            "relation_id", "source_doc_key", "source_type", "drug", "target", "relation_label", "assertion", "review_state"
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=medisense_analytics_export.csv"},
        )

    return JSONResponse({"provenance": provenance, "count": len(records), "records": records})
