from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.connection import Base, get_engine, init_db_engine
from backend.app.main import create_app


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_contract.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("MEDISENSE_AUTH_SECRET", "test-secret-key-for-contract-tests-123")
    monkeypatch.setenv("CURATED_DATA_DIR", str(tmp_path / "curated"))
    get_settings.cache_clear()
    init_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=get_engine())

    app = create_app()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def _get_token(client: TestClient, actor_id: str, role: str) -> str:
    r = client.post("/api/v1/auth/session", json={"actor_id": actor_id, "role": role})
    assert r.status_code == 200
    return r.json()["access_token"]


def test_analyze_validation_and_request_id(api_client: TestClient) -> None:
    token = _get_token(api_client, "analyst_1", "analyst")
    headers = {"Authorization": f"Bearer {token}"}

    # Empty text -> 422
    r_empty = api_client.post("/api/v1/analyze", json={"text": "   "}, headers=headers)
    assert r_empty.status_code == 422

    # Oversized text -> 422
    r_big = api_client.post("/api/v1/analyze", json={"text": "a" * 10005}, headers=headers)
    assert r_big.status_code == 422

    # Valid text
    r_ok = api_client.post(
        "/api/v1/analyze",
        json={"text": "I take Drug X for migraines, but Drug Y gives me dizziness.", "source_type": "manual_demo"},
        headers=headers,
    )
    assert r_ok.status_code == 200
    assert "X-Request-ID" in r_ok.headers
    body = r_ok.json()
    assert body["status"] == "completed"
    assert len(body["entities"]) >= 2
    assert len(body["relations"]) >= 1


def test_rbac_enforcement_and_raw_text_export_protection(api_client: TestClient) -> None:
    # Unauthenticated -> 401
    r_unauth = api_client.get("/api/v1/reviews/queue")
    assert r_unauth.status_code == 401

    demo_tok = _get_token(api_client, "demo_1", "demo")
    analyst_tok = _get_token(api_client, "analyst_1", "analyst")
    reviewer_tok = _get_token(api_client, "rev_1", "reviewer")

    # Demo cannot view review queue or analytics -> 403
    assert api_client.get("/api/v1/reviews/queue", headers={"Authorization": f"Bearer {demo_tok}"}).status_code == 403
    assert api_client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {demo_tok}"}).status_code == 403

    # Analyst cannot submit review or batch job -> 403
    assert api_client.get("/api/v1/reviews/queue", headers={"Authorization": f"Bearer {analyst_tok}"}).status_code == 403
    assert (
        api_client.post(
            "/api/v1/batch-jobs",
            json={"split_name": "dev", "limit": 5},
            headers={"Authorization": f"Bearer {analyst_tok}"},
        ).status_code
        == 403
    )

    # Analyst cannot export raw text -> 403, but can export aggregate -> 200
    assert (
        api_client.get("/api/v1/analytics/export?format=json&include_raw_text=true", headers={"Authorization": f"Bearer {analyst_tok}"}).status_code
        == 403
    )
    r_exp = api_client.get("/api/v1/analytics/export?format=json", headers={"Authorization": f"Bearer {analyst_tok}"})
    assert r_exp.status_code == 200
    assert "CADECv2" in r_exp.json()["provenance"]["dataset"]

    # Reviewer can access queue -> 200
    assert api_client.get("/api/v1/reviews/queue", headers={"Authorization": f"Bearer {reviewer_tok}"}).status_code == 200
