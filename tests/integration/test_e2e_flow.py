from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.connection import Base, get_engine, init_db_engine
from backend.app.main import create_app


@pytest.fixture()
def e2e_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_e2e.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("MEDISENSE_AUTH_SECRET", "test-secret-key-for-e2e-tests-123")
    monkeypatch.setenv("CURATED_DATA_DIR", str(tmp_path / "curated"))
    get_settings.cache_clear()
    init_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=get_engine())

    app = create_app()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def _tok(client: TestClient, actor_id: str, role: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/session", json={"actor_id": actor_id, "role": role})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_e2e_analyze_persist_review_graph_and_blind_annotation(e2e_client: TestClient) -> None:
    admin_h = _tok(e2e_client, "admin_1", "admin")
    rev_a_h = _tok(e2e_client, "reviewer_a", "reviewer")
    rev_b_h = _tok(e2e_client, "reviewer_b", "reviewer")

    # 1. Analyze text
    text = "I take Drug X for migraines, but Drug Y gives me dizziness. I had headaches before starting Drug Y."
    r_ana = e2e_client.post("/api/v1/analyze", json={"text": text, "source_type": "manual_demo"}, headers=admin_h)
    assert r_ana.status_code == 200
    data = r_ana.json()
    run_id = data["run_id"]

    # 2. Retrieve report & verify exact offsets
    r_rep = e2e_client.get(f"/api/v1/reports/{run_id}", headers=admin_h)
    assert r_rep.status_code == 200
    rep = r_rep.json()
    for ent in rep["entities"]:
        assert rep["raw_text"][ent["start"] : ent["end"]] == ent["text"]

    # 3. Default graph excludes unreviewed edges
    g_before = e2e_client.get("/api/v1/analytics/relations", headers=admin_h).json()
    assert len(g_before["edges"]) == 0

    # 4. Submit review on first relation; verify original prediction preserved in audit history
    target_rel = next(r for r in rep["relations"] if "Drug Y" in r["drug_text"] and "dizziness" in r["target_text"])
    r_rev = e2e_client.post(
        "/api/v1/reviews",
        json={
            "relation_id": target_rel["db_relation_id"],
            "decision": "ACCEPT",
            "corrected_label": target_rel["label"],
            "corrected_assertion": target_rel["assertion"],
            "corrected_temporal": target_rel["temporal_relation"],
            "corrected_outcome": target_rel["reported_outcome"],
            "notes": "Verified evidence span matches patient attribution.",
        },
        headers=rev_a_h,
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["original_label"] == target_rel["label"]

    # Graph now includes the reviewed edge
    g_after = e2e_client.get("/api/v1/analytics/relations", headers=admin_h).json()
    assert len(g_after["edges"]) == 1
    assert g_after["edges"][0]["drug"] == "Drug Y"

    # 5. Blind annotation workflow: seed from dev split, hide predictions, dual-annotate, adjudicate, compute IAA
    r_seed = e2e_client.post("/api/v1/annotations/seed", json={"split_name": "dev", "limit": 2}, headers=admin_h)
    assert r_seed.status_code == 201
    assert r_seed.json()["created"] == 2

    tasks = e2e_client.get("/api/v1/annotations/tasks?blind=true", headers=rev_a_h).json()["tasks"]
    assert len(tasks) == 2
    for t in tasks:
        assert "predicted_label" not in t
        assert "score" not in t
        assert "submissions" not in t

    for idx, t in enumerate(tasks):
        ev_end = min(len(t["raw_text"]), max(t["target_end"], 10))
        assert e2e_client.post(
            f"/api/v1/annotations/tasks/{t['task_id']}/submit",
            json={
                "relation_label": "PATIENT_REPORTED_ASSOCIATION",
                "assertion_label": "PRESENT",
                "evidence_start": 0,
                "evidence_end": ev_end,
            },
            headers=rev_a_h,
        ).status_code == 201
        assert e2e_client.post(
            f"/api/v1/annotations/tasks/{t['task_id']}/submit",
            json={
                "relation_label": "PATIENT_REPORTED_ASSOCIATION" if idx == 0 else "UNCERTAIN",
                "assertion_label": "PRESENT",
                "evidence_start": 0,
                "evidence_end": ev_end,
            },
            headers=rev_b_h,
        ).status_code == 201
        assert e2e_client.post(
            f"/api/v1/annotations/tasks/{t['task_id']}/adjudicate",
            json={
                "relation_label": "PATIENT_REPORTED_ASSOCIATION",
                "assertion_label": "PRESENT",
                "evidence_start": 0,
                "evidence_end": ev_end,
                "adjudication_notes": "Adjudicated after checking span context.",
            },
            headers=admin_h,
        ).status_code == 200

    iaa = e2e_client.get("/api/v1/annotations/iaa", headers=admin_h).json()
    assert iaa["dual_annotated_count"] == 2
    assert iaa["adjudicated_count"] == 2
    assert iaa["relation_cohens_kappa"] is not None
