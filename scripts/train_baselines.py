from __future__ import annotations

import json
import os
from pathlib import Path

from ml.data.schemas import NormalizedDocument
from ml.models.ade_classifier import train_and_evaluate_doc_classifiers
from ml.models.ner import train_and_evaluate_baseline_ner


_ROOT = Path(__file__).resolve().parents[1]


def load_split(path: Path) -> list[NormalizedDocument]:
    with path.open(encoding="utf-8") as f:
        return [NormalizedDocument.model_validate_json(line) for line in f if line.strip()]


def main() -> None:
    processed_dir = Path(os.getenv("PROCESSED_DATA_DIR", str(_ROOT / "data" / "processed")))
    artifacts_dir = Path(os.getenv("ARTIFACTS_DIR", str(_ROOT / "artifacts")))

    train_docs = load_split(processed_dir / "train.jsonl")
    dev_docs = load_split(processed_dir / "dev.jsonl")
    test_docs = load_split(processed_dir / "test.jsonl")

    _, doc_metrics = train_and_evaluate_doc_classifiers(train_docs, dev_docs, test_docs, artifacts_dir)
    _, ner_metrics = train_and_evaluate_baseline_ner(train_docs, test_docs, artifacts_dir)

    out = {
        "classification_metrics": doc_metrics,
        "baseline_ner_metrics": ner_metrics,
    }
    (artifacts_dir / "baseline_metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("Doc ADE LogReg F1:", doc_metrics["models"]["doc-multilabel-tfidf-logreg-v1"]["ade_present"]["f1"])
    print("Doc Indication LogReg F1:", doc_metrics["models"]["doc-multilabel-tfidf-logreg-v1"]["indication_present"]["f1"])
    print("Span Role ADR vs Ind F1:", doc_metrics["models"]["span-role-logreg-v1"]["f1"])
    print("Baseline NER Native 5-class micro_f1:", ner_metrics["native_5class_all"]["micro_f1"])
    print("Baseline NER Downstream 4-class micro_f1:", ner_metrics["downstream_4class_all"]["micro_f1"])


if __name__ == "__main__":
    main()
