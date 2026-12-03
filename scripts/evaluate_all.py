from __future__ import annotations

import os
from pathlib import Path

from ml.evaluation.run_experiments import build_all_evaluation_metrics


_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    processed_dir = Path(os.getenv("PROCESSED_DATA_DIR", str(_ROOT / "data" / "processed")))
    artifacts_dir = Path(os.getenv("ARTIFACTS_DIR", str(_ROOT / "artifacts")))
    fixtures_path = _ROOT / "tests" / "fixtures" / "clinical_vignettes_v1.json"
    reviewed_path = Path(os.getenv("CURATED_DATA_DIR", str(_ROOT / "data" / "curated"))) / "medisense_reviewed_v1.json"

    res = build_all_evaluation_metrics(processed_dir, artifacts_dir, fixtures_path, reviewed_path)
    print("NER baseline micro F1:", res["supervised_ner"]["baseline"]["native_5class_all"]["micro_f1"])
    if res["supervised_ner"]["transformer"]:
        print("NER electra-small micro F1:", res["supervised_ner"]["transformer"]["native_5class_all"]["micro_f1"])
    print("Proxy FP reduction E1->E3 (%):", res["cadecv2_entity_role_proxy"]["false_positive_reduction_e1_to_e3_pct"])
    print("Synthetic suite pass rate:", res["synthetic_eval_v1"]["pass_rate"])
    print("Mean latency (ms):", res["operational"]["mean_latency_ms"])


if __name__ == "__main__":
    main()
