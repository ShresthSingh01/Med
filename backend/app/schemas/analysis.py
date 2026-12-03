from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class AnalyzeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10000)
    source_type: Literal["manual_demo", "cadec_sample", "research_upload"] = "manual_demo"
    source_doc_key: str | None = Field(default=None, max_length=128)
    language: str = Field(default="en", min_length=2, max_length=16)
    store_source_text: bool = True
    ner_backend: Literal["auto", "baseline", "transformer"] = "auto"

    @field_validator("text")
    @classmethod
    def _non_whitespace(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Text must contain non-whitespace characters.")
        return v


class DrugNormalizationOut(BaseModel):
    surface_form: str
    canonical_name: str | None
    drug_class: str | None
    mapping_status: Literal["RESOLVED", "UNRESOLVED"]
    mapping_source: str


class EntityOut(BaseModel):
    entity_id: str
    text: str
    label: str
    native_label: str
    downstream_label: str
    start: int = Field(..., ge=0)
    end: int = Field(..., gt=0)
    sentence_ordinal: int = Field(..., ge=0)
    score: float | None = None
    match_source: str
    model_version: str | None = None
    origin: str
    normalization: DrugNormalizationOut | None = None


class RelationOut(BaseModel):
    relation_id: str
    db_relation_id: str | None = None
    drug_entity_id: str
    target_entity_id: str
    drug_text: str
    target_text: str
    label: Literal["TREATMENT_FOR", "PATIENT_REPORTED_ASSOCIATION", "NO_RELATION", "UNCERTAIN"]
    assertion: Literal["PRESENT", "NEGATED", "HYPOTHETICAL", "HISTORICAL", "PRE_EXISTING", "UNCERTAIN"]
    assertion_cue: str | None = None
    temporal_relation: Literal["BEFORE_MEDICATION", "AFTER_MEDICATION", "DURING_MEDICATION", "UNCLEAR"]
    temporal_evidence: str | None = None
    reported_outcome: Literal["IMPROVED", "WORSENED", "UNCHANGED", "MEDICATION_STOPPED", "UNKNOWN"]
    outcome_evidence: str | None = None
    score: float
    evidence_start: int = Field(..., ge=0)
    evidence_end: int = Field(..., ge=0)
    evidence: str
    pairing_rule: str
    rationale: str
    origin: str
    model_version: str
    review_state: str


class DocClassificationOut(BaseModel):
    ade_present: bool
    ade_score: float
    ade_threshold: float
    indication_present: bool
    indication_score: float
    indication_threshold: float
    model_version: str
    origin: str


class SentenceOut(BaseModel):
    ordinal: int
    start: int
    end: int
    text: str


class AnalyzeResponse(BaseModel):
    run_id: str
    document_id: str | None = None
    status: str
    pipeline_version: str
    model_versions: dict[str, str]
    duration_ms: float
    raw_text: str | None = None
    sentences: list[SentenceOut]
    doc_classification: DocClassificationOut
    entities: list[EntityOut]
    relations: list[RelationOut]
    warnings: list[str]
    requires_human_review: bool = True


class BatchJobCreateRequest(BaseModel):
    dataset_name: str = "CADECv2"
    split_name: Literal["train", "dev", "test"] = "dev"
    limit: int = Field(default=25, ge=1, le=200)
    ner_backend: Literal["auto", "baseline", "transformer"] = "baseline"


class BatchJobOut(BaseModel):
    job_id: str
    dataset_name: str
    split_name: str
    limit: int
    status: str
    total_documents: int
    processed_documents: int
    failed_documents: int
    errors: list[dict[str, str]]
    created_by: str
    created_at: str
    completed_at: str | None = None
