from __future__ import annotations

from pathlib import Path
from backend.app.core.config import get_settings
from ml.pipeline.orchestrator import AnalysisOrchestrator

_orchestrator: AnalysisOrchestrator | None = None


def get_orchestrator() -> AnalysisOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        settings = get_settings()
        _orchestrator = AnalysisOrchestrator(settings.artifacts_dir, prefer_transformer_ner=True)
    return _orchestrator


def reset_orchestrator() -> None:
    global _orchestrator
    _orchestrator = None
