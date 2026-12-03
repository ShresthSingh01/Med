from __future__ import annotations

import os
from pathlib import Path

from ml.models.transformer_ner import train_and_evaluate_transformer_ner
from scripts.train_baselines import load_split


_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    processed_dir = Path(os.getenv("PROCESSED_DATA_DIR", str(_ROOT / "data" / "processed")))
    artifacts_dir = Path(os.getenv("ARTIFACTS_DIR", str(_ROOT / "artifacts")))

    train_docs = load_split(processed_dir / "train.jsonl")
    dev_docs = load_split(processed_dir / "dev.jsonl")
    test_docs = load_split(processed_dir / "test.jsonl")

    _, metrics = train_and_evaluate_transformer_ner(
        train_docs=train_docs,
        dev_docs=dev_docs,
        test_docs=test_docs,
        artifacts_dir=artifacts_dir,
        epochs=3,
        batch_size=32,
        lr=5e-5,
    )
    print("Transformer NER Native 5-class micro_f1:", metrics["native_5class_all"]["micro_f1"])
    print("Transformer NER Native Contiguous micro_f1:", metrics["native_5class_contiguous_only"]["micro_f1"])
    print("Transformer NER Downstream 4-class micro_f1:", metrics["downstream_4class_all"]["micro_f1"])


if __name__ == "__main__":
    main()
