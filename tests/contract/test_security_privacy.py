from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.connection import Base, get_engine, init_db_engine
from backend.app.main import create_app


def test_raw_patient_text_never_logged_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    db_file = tmp_path / "sec_privacy.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("MEDISENSE_AUTH_SECRET", "privacy-test-secret-12345")
    monkeypatch.setenv("LOG_RAW_TEXT", "false")
    get_settings.cache_clear()
    init_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=get_engine())

    sentinel_secret_phrase = "UNIQUE_PATIENT_CONFIDENTIAL_PHRASE_998877"
    app = create_app()
    with caplog.at_level(logging.INFO):
        with TestClient(app) as client:
            tok = client.post("/api/v1/auth/session", json={"actor_id": "sec_user", "role": "analyst"}).json()["access_token"]
            r = client.post(
                "/api/v1/analyze",
                json={"text": f"I take Cymbalta and had {sentinel_secret_phrase}."},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r.status_code == 200

    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert sentinel_secret_phrase not in all_logs
    get_settings.cache_clear()
