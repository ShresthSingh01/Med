from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

NativeCadecLabel = Literal["Drug", "ADR", "Disease", "Symptom", "Finding"]
DownstreamEntityLabel = Literal["DRUG", "ADE", "DISORDER_SYMPTOM", "FINDING_UNRESOLVED"]
SplitName = Literal["train", "dev", "test"]

NATIVE_TO_DOWNSTREAM: dict[str, DownstreamEntityLabel] = {
    "Drug": "DRUG",
    "ADR": "ADE",
    "Disease": "DISORDER_SYMPTOM",
    "Symptom": "DISORDER_SYMPTOM",
    "Finding": "FINDING_UNRESOLVED",
}


class SpanSegment(BaseModel):
    start: int = Field(..., ge=0)
    end: int = Field(..., gt=0)


class GoldEntity(BaseModel):
    entity_id: str
    native_label: NativeCadecLabel
    downstream_label: DownstreamEntityLabel
    text: str
    segments: list[SpanSegment]
    start: int = Field(..., ge=0)
    end: int = Field(..., gt=0)
    is_discontinuous: bool = False
    offset_reconciled: bool = False
    offset_valid: bool = True
    offset_warning: str | None = None
    source_provenance: str = "cadecv2_gold"


class AnnotatorNote(BaseModel):
    note_id: str
    target_entity_id: str
    note: str


class SentenceSpan(BaseModel):
    ordinal: int = Field(..., ge=0)
    start: int = Field(..., ge=0)
    end: int = Field(..., ge=0)
    text: str


class NormalizedDocument(BaseModel):
    doc_id: str
    split: SplitName
    board_category: str
    implicit_topic_drug: str
    raw_text: str
    text_sha256: str
    sentences: list[SentenceSpan] = Field(default_factory=list)
    entities: list[GoldEntity] = Field(default_factory=list)
    annotator_notes: list[AnnotatorNote] = Field(default_factory=list)
    ade_present: bool
    indication_present: bool
    finding_present: bool
    parsing_warnings: list[str] = Field(default_factory=list)
    source_provenance: str = "cadecv2_csiro_v4"


class QuarantinedRecord(BaseModel):
    doc_id: str
    split: str | None = None
    reason: str
    ann_path: str | None = None
    txt_path: str | None = None


class DatasetAuditReport(BaseModel):
    dataset_name: str = "CADECv2"
    raw_data_dir: str
    total_ann_files: int
    total_txt_files: int
    matched_documents: int
    orphan_ann_count: int
    orphan_records: list[QuarantinedRecord]
    empty_ann_count: int
    total_entities: int
    discontinuous_entities: int
    reconciled_crlf_entities: int
    unreconciled_offset_entities: int
    parsing_exception_count: int
    parsing_exceptions: list[str]
    native_label_counts: dict[str, int]
    downstream_label_counts: dict[str, int]
    split_counts: dict[str, int]
    split_provenance: str
    overlap_checks: dict[str, int]


class SplitManifest(BaseModel):
    dataset_name: str = "CADECv2"
    split_provenance: str
    counts: dict[str, int]
    quarantined_counts: dict[str, int]
    overlap_checks: dict[str, int]
    file_checksums: dict[str, str]
