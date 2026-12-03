from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ReviewCreateRequest(BaseModel):
    relation_id: str
    decision: Literal["ACCEPT", "REJECT", "CORRECT"]
    corrected_label: Literal["TREATMENT_FOR", "PATIENT_REPORTED_ASSOCIATION", "NO_RELATION", "UNCERTAIN"]
    corrected_assertion: Literal["PRESENT", "NEGATED", "HYPOTHETICAL", "HISTORICAL", "PRE_EXISTING", "UNCERTAIN"]
    corrected_temporal: Literal["BEFORE_MEDICATION", "AFTER_MEDICATION", "DURING_MEDICATION", "UNCLEAR"] = "UNCLEAR"
    corrected_outcome: Literal["IMPROVED", "WORSENED", "UNCHANGED", "MEDICATION_STOPPED", "UNKNOWN"] = "UNKNOWN"
    notes: str | None = Field(default=None, max_length=2000)


class ReviewRecordOut(BaseModel):
    review_id: str
    relation_id: str
    reviewer_id: str
    decision: str
    original_label: str
    original_assertion: str
    corrected_label: str
    corrected_assertion: str
    corrected_temporal: str
    corrected_outcome: str
    notes: str | None
    created_at: str


class ReviewQueueItemOut(BaseModel):
    relation_id: str
    run_id: str
    document_id: str
    source_doc_key: str
    source_type: str
    drug_text: str
    target_text: str
    predicted_label: str
    predicted_assertion: str
    temporal_relation: str
    reported_outcome: str
    score: float
    evidence: str
    model_version: str
    origin: str
    review_state: str
    latest_review: ReviewRecordOut | None = None


class BlindTaskSeedRequest(BaseModel):
    split_name: Literal["train", "dev", "test"] = "dev"
    limit: int = Field(default=10, ge=1, le=50)


class BlindSubmissionRequest(BaseModel):
    annotator_alias: str | None = Field(default=None, max_length=64)
    relation_label: Literal["TREATMENT_FOR", "PATIENT_REPORTED_ASSOCIATION", "NO_RELATION", "UNCERTAIN"]
    assertion_label: Literal["PRESENT", "NEGATED", "HYPOTHETICAL", "HISTORICAL", "PRE_EXISTING", "UNCERTAIN"]
    temporal_label: Literal["BEFORE_MEDICATION", "AFTER_MEDICATION", "DURING_MEDICATION", "UNCLEAR"] = "UNCLEAR"
    outcome_label: Literal["IMPROVED", "WORSENED", "UNCHANGED", "MEDICATION_STOPPED", "UNKNOWN"] = "UNKNOWN"
    evidence_start: int = Field(..., ge=0)
    evidence_end: int = Field(..., gt=0)
    notes: str | None = Field(default=None, max_length=1500)


class AdjudicationRequest(BaseModel):
    relation_label: Literal["TREATMENT_FOR", "PATIENT_REPORTED_ASSOCIATION", "NO_RELATION", "UNCERTAIN"]
    assertion_label: Literal["PRESENT", "NEGATED", "HYPOTHETICAL", "HISTORICAL", "PRE_EXISTING", "UNCERTAIN"]
    temporal_label: Literal["BEFORE_MEDICATION", "AFTER_MEDICATION", "DURING_MEDICATION", "UNCLEAR"] = "UNCLEAR"
    outcome_label: Literal["IMPROVED", "WORSENED", "UNCHANGED", "MEDICATION_STOPPED", "UNKNOWN"] = "UNKNOWN"
    evidence_start: int = Field(..., ge=0)
    evidence_end: int = Field(..., gt=0)
    adjudication_notes: str | None = Field(default=None, max_length=2000)


class AuthSessionRequest(BaseModel):
    actor_id: str = Field(..., min_length=2, max_length=64)
    role: Literal["demo", "analyst", "reviewer", "admin"]
