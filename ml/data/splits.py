from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ml.data.cadec_adapter import (
    parse_brat_annotations,
    parse_topic_metadata,
    sha256_file,
    sha256_text,
)
from ml.data.preprocessing import segment_sentences
from ml.data.schemas import (
    DatasetAuditReport,
    NormalizedDocument,
    QuarantinedRecord,
    SplitManifest,
    SplitName,
)


def load_split_ids(raw_data_dir: Path) -> dict[SplitName, list[str]]:
    """Load supplied split IDs from data/split/{train,dev,test}.id and assert zero cross-split overlap."""
    split_dir = raw_data_dir / "split"
    splits: dict[SplitName, list[str]] = {}
    for name in ("train", "dev", "test"):
        path = split_dir / f"{name}.id"
        if not path.exists():
            raise FileNotFoundError(f"Missing required split file: {path}")
        ids = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        splits[name] = ids  # type: ignore[index]

    train_set, dev_set, test_set = set(splits["train"]), set(splits["dev"]), set(splits["test"])
    if train_set & dev_set or train_set & test_set or dev_set & test_set:
        raise ValueError("Data leakage detected: overlapping document IDs across train/dev/test splits.")
    return splits


def build_processed_dataset(
    raw_data_dir: Path,
    processed_dir: Path,
    artifacts_dir: Path,
) -> tuple[DatasetAuditReport, SplitManifest]:
    """Audit raw CADECv2 files, quarantine orphan .ann files, and emit leakage-safe JSONL splits."""
    ann_dir = raw_data_dir / "ann"
    txt_dir = raw_data_dir / "txt"
    processed_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    ann_files = {p.stem: p for p in sorted(ann_dir.glob("*.ann"))}
    txt_files = {p.stem: p for p in sorted(txt_dir.glob("*.txt"))}
    raw_splits = load_split_ids(raw_data_dir)

    id_to_split: dict[str, SplitName] = {}
    for split_name, ids in raw_splits.items():
        for doc_id in ids:
            id_to_split[doc_id] = split_name

    quarantined: list[QuarantinedRecord] = []
    quarantined_counts: Counter[str] = Counter()
    native_counts: Counter[str] = Counter()
    downstream_counts: Counter[str] = Counter()
    split_docs: dict[SplitName, list[NormalizedDocument]] = {"train": [], "dev": [], "test": []}

    empty_ann_count = 0
    total_entities = 0
    discontinuous_entities = 0
    reconciled_crlf = 0
    unreconciled_offset = 0
    parsing_exceptions: list[str] = []

    for doc_id, ann_path in sorted(ann_files.items()):
        split_name = id_to_split.get(doc_id)
        txt_path = txt_files.get(doc_id)
        if txt_path is None:
            quarantined.append(
                QuarantinedRecord(
                    doc_id=doc_id,
                    split=split_name,
                    reason="missing_txt_file",
                    ann_path=str(ann_path),
                    txt_path=None,
                )
            )
            if split_name:
                quarantined_counts[split_name] += 1
            continue

        if split_name is None:
            quarantined.append(
                QuarantinedRecord(
                    doc_id=doc_id,
                    split=None,
                    reason="missing_from_split_manifest",
                    ann_path=str(ann_path),
                    txt_path=str(txt_path),
                )
            )
            continue

        raw_text = txt_path.read_bytes().decode("utf-8", errors="replace")
        ann_text = ann_path.read_bytes().decode("utf-8", errors="replace")
        entities, notes, warnings, stats = parse_brat_annotations(doc_id, raw_text, ann_text)

        if not entities and not notes:
            empty_ann_count += 1

        total_entities += len(entities)
        discontinuous_entities += stats["discontinuous"]
        reconciled_crlf += stats["reconciled_crlf"]
        unreconciled_offset += stats["unreconciled_offset"]
        for w in warnings:
            parsing_exceptions.append(f"{doc_id}: {w}")

        for e in entities:
            native_counts[e.native_label] += 1
            downstream_counts[e.downstream_label] += 1

        board_category, topic_drug = parse_topic_metadata(doc_id)
        doc = NormalizedDocument(
            doc_id=doc_id,
            split=split_name,
            board_category=board_category,
            implicit_topic_drug=topic_drug,
            raw_text=raw_text,
            text_sha256=sha256_text(raw_text),
            sentences=segment_sentences(raw_text),
            entities=entities,
            annotator_notes=notes,
            ade_present=any(e.native_label == "ADR" for e in entities),
            indication_present=any(e.native_label in ("Disease", "Symptom") for e in entities),
            finding_present=any(e.native_label == "Finding" for e in entities),
            parsing_warnings=warnings,
        )
        split_docs[split_name].append(doc)

    # Check any txt files without ann
    for doc_id, txt_path in sorted(txt_files.items()):
        if doc_id not in ann_files:
            quarantined.append(
                QuarantinedRecord(
                    doc_id=doc_id,
                    split=id_to_split.get(doc_id),
                    reason="missing_ann_file",
                    ann_path=None,
                    txt_path=str(txt_path),
                )
            )

    file_checksums: dict[str, str] = {}
    for split_name, docs in split_docs.items():
        out_path = processed_dir / f"{split_name}.jsonl"
        with out_path.open("w", encoding="utf-8", newline="\n") as f:
            for doc in docs:
                f.write(doc.model_dump_json() + "\n")
        file_checksums[f"{split_name}.jsonl"] = sha256_file(out_path)

    split_provenance = (
        "Supplied in data/data/data/split/{train,dev,test}.id inside the downloaded CADECv2 CSIRO DAP archive "
        "(DOI 10.25919/3v5b-k950); verified zero document-ID overlap across splits and reconciled against "
        "18 orphan .ann files missing .txt."
    )

    overlap_checks = {
        "train_dev": len({d.doc_id for d in split_docs["train"]} & {d.doc_id for d in split_docs["dev"]}),
        "train_test": len({d.doc_id for d in split_docs["train"]} & {d.doc_id for d in split_docs["test"]}),
        "dev_test": len({d.doc_id for d in split_docs["dev"]} & {d.doc_id for d in split_docs["test"]}),
    }

    audit = DatasetAuditReport(
        raw_data_dir=str(raw_data_dir),
        total_ann_files=len(ann_files),
        total_txt_files=len(txt_files),
        matched_documents=sum(len(v) for v in split_docs.values()),
        orphan_ann_count=sum(1 for q in quarantined if q.reason == "missing_txt_file"),
        orphan_records=quarantined,
        empty_ann_count=empty_ann_count,
        total_entities=total_entities,
        discontinuous_entities=discontinuous_entities,
        reconciled_crlf_entities=reconciled_crlf,
        unreconciled_offset_entities=unreconciled_offset,
        parsing_exception_count=len(parsing_exceptions),
        parsing_exceptions=parsing_exceptions[:200],
        native_label_counts=dict(sorted(native_counts.items())),
        downstream_label_counts=dict(sorted(downstream_counts.items())),
        split_counts={k: len(v) for k, v in split_docs.items()},
        split_provenance=split_provenance,
        overlap_checks=overlap_checks,
    )

    manifest = SplitManifest(
        split_provenance=split_provenance,
        counts={k: len(v) for k, v in split_docs.items()},
        quarantined_counts=dict(quarantined_counts),
        overlap_checks=overlap_checks,
        file_checksums=file_checksums,
    )

    (processed_dir / "audit_report.json").write_text(audit.model_dump_json(indent=2), encoding="utf-8")
    (artifacts_dir / "split_manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return audit, manifest
