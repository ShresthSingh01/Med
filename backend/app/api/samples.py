from __future__ import annotations

import json

from fastapi import APIRouter, Depends

from backend.app.core.auth import Actor, require_permission
from backend.app.core.config import Settings, get_settings

router = APIRouter(prefix="/samples", tags=["samples"])


@router.get("")
def list_samples(
    actor: Actor = Depends(require_permission("read_demo")),
    settings: Settings = Depends(get_settings),
):
    """Return clearly labelled synthetic demonstration vignettes + approved CADECv2 dev excerpts (never test split)."""
    samples = [
        {
            "sample_id": "syn_prd_5_1",
            "title": "Mixed Treatment, ADR & Pre-existing (PRD 5.1)",
            "source_type": "manual_demo",
            "provenance_badge": "Synthetic Demonstration Data",
            "text": "I take Drug X for migraines, but Drug Y gives me dizziness. I had headaches before starting Drug Y.",
        },
        {
            "sample_id": "syn_neg_hypo",
            "title": "Negation & Hypothetical Context",
            "source_type": "manual_demo",
            "provenance_badge": "Synthetic Demonstration Data",
            "text": "I started Cymbalta for fibromyalgia and had no nausea. Could this cause fatigue? Years ago I used to have insomnia.",
        },
        {
            "sample_id": "syn_outcome_stopped",
            "title": "Temporal & Medication Stopped Outcome",
            "source_type": "manual_demo",
            "provenance_badge": "Synthetic Demonstration Data",
            "text": "After starting Cozaar I developed severe dizziness, so I stopped taking Cozaar and the dizziness resolved.",
        },
    ]

    dev_file = settings.processed_data_dir / "dev.jsonl"
    if dev_file.exists():
        added = 0
        with dev_file.open(encoding="utf-8") as f:
            for line in f:
                if added >= 4:
                    break
                if not line.strip():
                    continue
                doc = json.loads(line)
                labels = {e["native_label"] for e in doc["entities"]}
                if "Drug" in labels and "ADR" in labels and 80 <= len(doc["raw_text"]) <= 600:
                    samples.append(
                        {
                            "sample_id": doc["doc_id"],
                            "title": f"CADECv2 Dev Sample ({doc['doc_id']})",
                            "source_type": "cadec_sample",
                            "provenance_badge": "CADECv2 Dev Excerpt (CC BY 4.0)",
                            "text": doc["raw_text"],
                        }
                    )
                    added += 1

    return {"samples": samples}
