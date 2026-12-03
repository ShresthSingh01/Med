from __future__ import annotations

import hashlib
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.database.models import (
    AnalysisRun,
    Assertion,
    AuditEvent,
    DatasetSource,
    Document,
    Entity,
    Relation,
    Sentence,
)


def ensure_dataset_source(
    db: Session,
    name: str,
    version: str = "v4",
    licence: str = "CC BY 4.0",
    url_or_doi: str = "https://doi.org/10.25919/3v5b-k950",
    checksum: str = "68a09a83df524da9acb82bd2eb4c2da82301f2997736e9c2fd885e5c28cb89b1",
) -> DatasetSource:
    existing = db.query(DatasetSource).filter(DatasetSource.name == name, DatasetSource.version == version).first()
    if existing:
        return existing
    src = DatasetSource(
        source_id=str(uuid.uuid4()),
        name=name,
        version=version,
        licence=licence,
        url_or_doi=url_or_doi,
        checksum=checksum,
        notes="CSIRO DAP CADECv2 collection" if name == "CADECv2" else "User/demo analysis input",
    )
    db.add(src)
    db.flush()
    return src


def persist_analysis_result(
    db: Session,
    raw_text: str,
    result: dict[str, Any],
    source_type: str = "manual_demo",
    source_doc_key: str | None = None,
    language: str = "en",
    store_source_text: bool = True,
    dataset_split: str | None = None,
    board_category: str | None = None,
    implicit_topic_drug: str | None = None,
    source_id: str | None = None,
    batch_job_id: str | None = None,
) -> dict[str, Any]:
    """Persist document, sentences, entities, relations, and assertions; map DB relation IDs back."""
    doc_id = str(uuid.uuid4())
    run_id = result["run_id"]
    text_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

    stored_text = raw_text if store_source_text else "[REDACTED_BY_PRIVACY_POLICY]"
    doc = Document(
        document_id=doc_id,
        source_id=source_id,
        source_doc_key=source_doc_key or f"{source_type}_{run_id[:12]}",
        source_type=source_type,
        dataset_split=dataset_split,
        board_category=board_category,
        implicit_topic_drug=implicit_topic_drug,
        raw_text=stored_text,
        text_sha256=text_hash,
        language=language,
        store_source_text=store_source_text,
    )
    db.add(doc)

    for s in result["sentences"]:
        db.add(
            Sentence(
                sentence_id=str(uuid.uuid4()),
                document_id=doc_id,
                ordinal=s["ordinal"],
                start=s["start"],
                end=s["end"],
                text=s["text"] if store_source_text else "[REDACTED]",
            )
        )

    run = AnalysisRun(
        run_id=run_id,
        document_id=doc_id,
        batch_job_id=batch_job_id,
        pipeline_version=result["pipeline_version"],
        model_versions=result["model_versions"],
        doc_classification=result["doc_classification"],
        status=result["status"],
        duration_ms=result["duration_ms"],
    )
    db.add(run)

    local_to_db_ent: dict[str, str] = {}
    for ent in result["entities"]:
        db_eid = str(uuid.uuid4())
        local_to_db_ent[ent["entity_id"]] = db_eid
        db.add(
            Entity(
                entity_id=db_eid,
                local_entity_id=ent["entity_id"],
                run_id=run_id,
                document_id=doc_id,
                sentence_ordinal=ent["sentence_ordinal"],
                text=ent["text"],
                label=ent["label"],
                native_label=ent["native_label"],
                start=ent["start"],
                end=ent["end"],
                segments=[{"start": ent["start"], "end": ent["end"]}],
                source_type=ent["origin"],
                model_version=ent.get("model_version"),
                score=ent.get("score"),
                normalization=ent.get("normalization"),
            )
        )

    for rel in result["relations"]:
        db_rid = str(uuid.uuid4())
        rel["db_relation_id"] = db_rid
        db.add(
            Relation(
                relation_id=db_rid,
                local_relation_id=rel["relation_id"],
                run_id=run_id,
                document_id=doc_id,
                drug_entity_id=local_to_db_ent[rel["drug_entity_id"]],
                target_entity_id=local_to_db_ent[rel["target_entity_id"]],
                drug_text=rel["drug_text"],
                target_text=rel["target_text"],
                label=rel["label"],
                score=rel["score"],
                evidence_start=rel["evidence_start"],
                evidence_end=rel["evidence_end"],
                evidence=rel["evidence"] if store_source_text else "[REDACTED]",
                pairing_rule=rel["pairing_rule"],
                rationale=rel["rationale"],
                origin=rel["origin"],
                model_version=rel["model_version"],
                review_state=rel.get("review_state", "PENDING"),
            )
        )
        db.add(
            Assertion(
                assertion_id=str(uuid.uuid4()),
                relation_id=db_rid,
                assertion_label=rel["assertion"],
                assertion_cue=rel.get("assertion_cue"),
                temporal_label=rel["temporal_relation"],
                temporal_evidence=rel.get("temporal_evidence"),
                outcome_label=rel["reported_outcome"],
                outcome_evidence=rel.get("outcome_evidence"),
            )
        )

    db.commit()
    result["document_id"] = doc_id
    return result


def log_audit_event(
    db: Session,
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            event_id=str(uuid.uuid4()),
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
        )
    )
    db.commit()
