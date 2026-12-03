from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.database.connection import get_engine, init_db_engine
from backend.app.main import create_app


def _pg_reachable(url: str) -> bool:
    try:
        eng = init_db_engine(url)
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def test_live_postgres_persistence_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    pg_url = os.getenv("DATABASE_URL", "postgresql+psycopg://medisense:medisense_dev@localhost:5432/medisense")
    if not _pg_reachable(pg_url):
        pytest.skip("PostgreSQL container not reachable")

    monkeypatch.setenv("DATABASE_URL", pg_url)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        tok = client.post("/api/v1/auth/session", json={"actor_id": "pg_tester", "role": "admin"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}

        r = client.post(
            "/api/v1/analyze",
            json={"text": "I take Drug X for migraines, but Drug Y gives me dizziness.", "source_type": "manual_demo"},
            headers=h,
        )
        assert r.status_code == 200
        run_id = r.json()["run_id"]

        # Verify persisted in PostgreSQL and clean up manual_demo submission
        r_get = client.get(f"/api/v1/reports/{run_id}", headers=h)
        assert r_get.status_code == 200
        assert r_get.json()["run_id"] == run_id

        r_del = client.delete(f"/api/v1/reports/{run_id}", headers=h)
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] is True
    get_settings.cache_clear()
