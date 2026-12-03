from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.connection import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class DatasetSource(Base):
    __tablename__ = "dataset_sources"

    source_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    licence: Mapped[str] = mapped_column(String(128), nullable=False)
    url_or_doi: Mapped[str] = mapped_column(String(256), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Document(Base):
    __tablename__ = "documents"

    document_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("dataset_sources.source_id", ondelete="RESTRICT"), nullable=True)
    source_doc_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False, default="manual_demo")
    dataset_split: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    board_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    implicit_topic_drug: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    text_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    store_source_text: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    sentences: Mapped[list["Sentence"]] = relationship(back_populates="document", cascade="all, delete-orphan", passive_deletes=True)
    runs: Mapped[list["AnalysisRun"]] = relationship(back_populates="document", cascade="all, delete-orphan", passive_deletes=True)


class Sentence(Base):
    __tablename__ = "sentences"

    sentence_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False, index=True)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    start: Mapped[int] = mapped_column(Integer, nullable=False)
    end: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="sentences")


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False, index=True)
    batch_job_id: Mapped[str | None] = mapped_column(ForeignKey("batch_jobs.job_id", ondelete="SET NULL"), nullable=True, index=True)
    pipeline_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model_versions: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    doc_classification: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="runs")
    entities: Mapped[list["Entity"]] = relationship(back_populates="run", cascade="all, delete-orphan", passive_deletes=True)
    relations: Mapped[list["Relation"]] = relationship(back_populates="run", cascade="all, delete-orphan", passive_deletes=True)


class Entity(Base):
    __tablename__ = "entities"

    entity_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    local_entity_id: Mapped[str] = mapped_column(String(32), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=True, index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False, index=True)
    sentence_ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    native_label: Mapped[str] = mapped_column(String(64), nullable=False)
    start: Mapped[int] = mapped_column(Integer, nullable=False)
    end: Mapped[int] = mapped_column(Integer, nullable=False)
    segments: Mapped[list[dict[str, int]]] = mapped_column(JSON, nullable=False, default=list)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)  # cadecv2_gold | supervised_prediction | rule_based_inference
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    normalization: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    run: Mapped["AnalysisRun | None"] = relationship(back_populates="entities")


class Relation(Base):
    __tablename__ = "relations"
    __table_args__ = (Index("ix_relations_label_review", "label", "review_state"),)

    relation_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    local_relation_id: Mapped[str] = mapped_column(String(32), nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False, index=True)
    drug_entity_id: Mapped[str] = mapped_column(ForeignKey("entities.entity_id", ondelete="CASCADE"), nullable=False)
    target_entity_id: Mapped[str] = mapped_column(ForeignKey("entities.entity_id", ondelete="CASCADE"), nullable=False)
    drug_text: Mapped[str] = mapped_column(String(256), nullable=False)
    target_text: Mapped[str] = mapped_column(String(256), nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_start: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_end: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    pairing_rule: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str] = mapped_column(String(64), nullable=False, default="rule_based_inference")
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    review_state: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)

    run: Mapped["AnalysisRun"] = relationship(back_populates="relations")
    assertion_record: Mapped["Assertion | None"] = relationship(back_populates="relation", uselist=False, cascade="all, delete-orphan", passive_deletes=True)
    reviews: Mapped[list["Review"]] = relationship(back_populates="relation", cascade="all, delete-orphan", passive_deletes=True)


class Assertion(Base):
    __tablename__ = "assertions"

    assertion_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    relation_id: Mapped[str] = mapped_column(ForeignKey("relations.relation_id", ondelete="CASCADE"), nullable=False, unique=True)
    assertion_label: Mapped[str] = mapped_column(String(32), nullable=False)
    assertion_cue: Mapped[str | None] = mapped_column(String(256), nullable=True)
    temporal_label: Mapped[str] = mapped_column(String(32), nullable=False, default="UNCLEAR")
    temporal_evidence: Mapped[str | None] = mapped_column(String(256), nullable=True)
    outcome_label: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    outcome_evidence: Mapped[str | None] = mapped_column(String(256), nullable=True)

    relation: Mapped["Relation"] = relationship(back_populates="assertion_record")


class Review(Base):
    __tablename__ = "reviews"

    review_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    relation_id: Mapped[str] = mapped_column(ForeignKey("relations.relation_id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # ACCEPT | REJECT | CORRECT
    original_label: Mapped[str] = mapped_column(String(64), nullable=False)
    original_assertion: Mapped[str] = mapped_column(String(32), nullable=False)
    corrected_label: Mapped[str] = mapped_column(String(64), nullable=False)
    corrected_assertion: Mapped[str] = mapped_column(String(32), nullable=False)
    corrected_temporal: Mapped[str] = mapped_column(String(32), nullable=False, default="UNCLEAR")
    corrected_outcome: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    relation: Mapped["Relation"] = relationship(back_populates="reviews")


class BlindAnnotationTask(Base):
    __tablename__ = "blind_annotation_tasks"

    task_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    doc_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    dataset_split: Mapped[str] = mapped_column(String(16), nullable=False)  # train | dev only for training eligibility
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    drug_text: Mapped[str] = mapped_column(String(256), nullable=False)
    drug_start: Mapped[int] = mapped_column(Integer, nullable=False)
    drug_end: Mapped[int] = mapped_column(Integer, nullable=False)
    target_text: Mapped[str] = mapped_column(String(256), nullable=False)
    target_start: Mapped[int] = mapped_column(Integer, nullable=False)
    target_end: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")  # OPEN | NEEDS_ADJUDICATION | ADJUDICATED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    submissions: Mapped[list["BlindAnnotationSubmission"]] = relationship(back_populates="task", cascade="all, delete-orphan")
    adjudication: Mapped["AnnotationAdjudication | None"] = relationship(back_populates="task", uselist=False, cascade="all, delete-orphan")


class BlindAnnotationSubmission(Base):
    __tablename__ = "blind_annotation_submissions"
    __table_args__ = (UniqueConstraint("task_id", "annotator_id", name="uq_blind_task_annotator"),)

    submission_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("blind_annotation_tasks.task_id", ondelete="CASCADE"), nullable=False, index=True)
    annotator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    relation_label: Mapped[str] = mapped_column(String(64), nullable=False)
    assertion_label: Mapped[str] = mapped_column(String(32), nullable=False)
    temporal_label: Mapped[str] = mapped_column(String(32), nullable=False, default="UNCLEAR")
    outcome_label: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    evidence_start: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_end: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    task: Mapped["BlindAnnotationTask"] = relationship(back_populates="submissions")


class AnnotationAdjudication(Base):
    __tablename__ = "annotation_adjudications"

    adjudication_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(ForeignKey("blind_annotation_tasks.task_id", ondelete="CASCADE"), nullable=False, unique=True)
    adjudicator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False, default="medisense_reviewed_v1")
    relation_label: Mapped[str] = mapped_column(String(64), nullable=False)
    assertion_label: Mapped[str] = mapped_column(String(32), nullable=False)
    temporal_label: Mapped[str] = mapped_column(String(32), nullable=False, default="UNCLEAR")
    outcome_label: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    evidence_start: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_end: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False)
    adjudication_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    task: Mapped["BlindAnnotationTask"] = relationship(back_populates="adjudication")


class BatchJob(Base):
    __tablename__ = "batch_jobs"

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    split_name: Mapped[str] = mapped_column(String(16), nullable=False)
    limit: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")  # queued | running | completed | completed_with_errors
    total_documents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_documents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_documents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False, default=list)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)
