from __future__ import annotations

import json
from pathlib import Path


def test_processed_splits_exist_and_are_leakage_free() -> None:
    manifest_path = Path(r"d:\SIG_Project\artifacts\split_manifest.json")
    audit_path = Path(r"d:\SIG_Project\data\processed\audit_report.json")
    assert manifest_path.exists(), "Run scripts/prepare_data.py first"
    assert audit_path.exists(), "Run scripts/prepare_data.py first"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit = json.loads(audit_path.read_text(encoding="utf-8"))

    assert manifest["overlap_checks"] == {"train_dev": 0, "train_test": 0, "dev_test": 0}
    assert manifest["counts"] == {"train": 2472, "dev": 350, "test": 708}
    assert audit["matched_documents"] == 3530
    assert audit["orphan_ann_count"] == 18
    assert audit["total_ann_files"] == 3548
    assert audit["total_txt_files"] == 3530

    # Verify Finding does not force ade_present or indication_present
    for split_name in ("train", "dev", "test"):
        jsonl = Path(rf"d:\SIG_Project\data\processed\{split_name}.jsonl")
        assert jsonl.exists()
        with jsonl.open(encoding="utf-8") as f:
            for line in f:
                doc = json.loads(line)
                labels = {e["native_label"] for e in doc["entities"]}
                assert doc["ade_present"] == ("ADR" in labels)
                assert doc["indication_present"] == bool(labels & {"Disease", "Symptom"})
