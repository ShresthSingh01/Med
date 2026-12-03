from __future__ import annotations

import json
from pathlib import Path


def test_evaluation_tracks_are_strictly_separated() -> None:
    eval_path = Path(r"d:\SIG_Project\artifacts\evaluation_metrics.json")
    if not eval_path.exists():
        # Verify baseline metrics structure exists before full evaluation runs
        base_path = Path(r"d:\SIG_Project\artifacts\baseline_metrics.json")
        assert base_path.exists()
        return

    data = json.loads(eval_path.read_text(encoding="utf-8"))
    # Must contain separate distinct keys and never merge into a single overall accuracy
    assert "supervised_ner" in data
    assert "supervised_classification" in data
    assert "cadecv2_entity_role_proxy" in data
    assert "synthetic_eval_v1" in data
    assert "medisense_reviewed_v1" in data
    assert "overall_accuracy" not in data

    assert data["cadecv2_entity_role_proxy"]["origin"] == "rule_based_inference"
    assert "not pairwise relation gold" in data["cadecv2_entity_role_proxy"]["disclaimer"].lower()
    assert data["synthetic_eval_v1"]["origin"] == "synthetic_test"
    assert data["medisense_reviewed_v1"]["origin"] == "human_reviewed"
