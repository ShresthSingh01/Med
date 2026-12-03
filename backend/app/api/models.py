from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from backend.app.core.auth import Actor, require_permission
from backend.app.core.config import Settings, get_settings

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/metrics")
def get_model_metrics(
    actor: Actor = Depends(require_permission("read_metrics")),
    settings: Settings = Depends(get_settings),
):
    """Return real persisted evaluation metrics (strictly separated across NER, classification, proxy, synthetic, and reviewed)."""
    eval_path = settings.artifacts_dir / "evaluation_metrics.json"
    if eval_path.exists():
        return json.loads(eval_path.read_text(encoding="utf-8"))

    baseline_path = settings.artifacts_dir / "baseline_metrics.json"
    if baseline_path.exists():
        return {
            "status": "partial_baseline_only",
            "baseline": json.loads(baseline_path.read_text(encoding="utf-8")),
        }

    raise HTTPException(
        status_code=404,
        detail={"code": "METRICS_NOT_FOUND", "message": "No evaluation artifacts found; run evaluation scripts first."},
    )
