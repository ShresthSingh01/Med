from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any

from ml.data.preprocessing import segment_sentences
from ml.data.schemas import NATIVE_TO_DOWNSTREAM
from ml.models.ade_classifier import MultiLabelDocArtifacts, load_doc_bundle
from ml.models.ner import BaselineLexiconBioNER, load_baseline_ner
from ml.models.normalization import normalize_drug_mention
from ml.models.relation import classify_candidate_pair, generate_candidate_pairs
from ml.models.transformer_ner import TransformerNER

PIPELINE_VERSION = "0.1.0"
_DEMO_DRUG_RE = re.compile(r"\bDrug\s+[A-Z0-9]+\b")


class AnalysisOrchestrator:
    """Shared deterministic analysis pipeline used by both single-doc and batch endpoints."""

    def __init__(self, artifacts_dir: Path, prefer_transformer_ner: bool = True) -> None:
        self.artifacts_dir = artifacts_dir
        self.doc_bundle: MultiLabelDocArtifacts | None = None
        self.baseline_ner: BaselineLexiconBioNER | None = None
        self.transformer_ner: TransformerNER | None = None

        doc_bundle_path = artifacts_dir / "models" / "doc_multilabel_bundle.pkl"
        if doc_bundle_path.exists():
            self.doc_bundle = load_doc_bundle(artifacts_dir)

        baseline_path = artifacts_dir / "models" / "ner_baseline_bio.pkl"
        if baseline_path.exists():
            self.baseline_ner = load_baseline_ner(artifacts_dir)

        tx_dir = artifacts_dir / "models" / "ner-electra-small-v1"
        if prefer_transformer_ner and (tx_dir / "config.json").exists():
            self.transformer_ner = TransformerNER(tx_dir)

    @property
    def active_ner_version(self) -> str:
        if self.transformer_ner is not None:
            return self.transformer_ner.model_version
        if self.baseline_ner is not None:
            return self.baseline_ner.model_version
        return "ner-uninitialized"

    def _merge_demo_drug_placeholders(self, raw_text: str, entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Detect explicit placeholder tokens like 'Drug X' / 'Drug Y' for synthetic/demo vignettes."""
        merged = list(entities)
        for m in _DEMO_DRUG_RE.finditer(raw_text):
            s, e = m.start(), m.end()
            # Replace or add if no DRUG already covers [s, e)
            overlaps_drug = any(
                ent["downstream_label"] == "DRUG" and not (ent["end"] <= s or ent["start"] >= e)
                for ent in merged
            )
            if not overlaps_drug:
                # Remove non-drug partial overlap on placeholder token (e.g. "Drug")
                merged = [ent for ent in merged if ent["end"] <= s or ent["start"] >= e]
                merged.append(
                    {
                        "text": raw_text[s:e],
                        "native_label": "Drug",
                        "downstream_label": "DRUG",
                        "start": s,
                        "end": e,
                        "score": 0.99,
                        "match_source": "demo_placeholder_ruler",
                        "model_version": "entity-ruler-demo-v1",
                        "origin": "rule_based_inference",
                    }
                )
        return sorted(merged, key=lambda x: (x["start"], x["end"]))

    def analyze(
        self,
        raw_text: str,
        ner_backend: str = "auto",
        allow_demo_placeholders: bool = True,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        if not raw_text or not raw_text.strip():
            raise ValueError("Input text must not be empty.")

        sentences = segment_sentences(raw_text)
        sent_tuples = [(s.start, s.end, s.text) for s in sentences]

        # Stage 3: NER
        use_tx = (ner_backend == "transformer") or (ner_backend == "auto" and self.transformer_ner is not None)
        if use_tx and self.transformer_ner is not None:
            raw_entities = self.transformer_ner.predict_entities(raw_text, sent_tuples)
            ner_version = self.transformer_ner.model_version
        elif self.baseline_ner is not None:
            raw_entities = self.baseline_ner.predict_entities(raw_text)
            ner_version = self.baseline_ner.model_version
        else:
            raw_entities = []
            ner_version = "ner-unavailable"

        if allow_demo_placeholders:
            raw_entities = self._merge_demo_drug_placeholders(raw_text, raw_entities)

        # Assign stable entity IDs, sentence ordinals, and normalization
        entities: list[dict[str, Any]] = []
        for idx, ent in enumerate(raw_entities, start=1):
            sent_ord = 0
            for s in sentences:
                if ent["start"] >= s.start and ent["end"] <= s.end:
                    sent_ord = s.ordinal
                    break
            norm = normalize_drug_mention(ent["text"]) if ent["downstream_label"] == "DRUG" else None
            entities.append(
                {
                    "entity_id": f"e{idx}",
                    "text": raw_text[ent["start"] : ent["end"]],
                    "label": ent["downstream_label"],
                    "native_label": ent["native_label"],
                    "downstream_label": ent["downstream_label"],
                    "start": ent["start"],
                    "end": ent["end"],
                    "sentence_ordinal": sent_ord,
                    "score": ent["score"],
                    "match_source": ent["match_source"],
                    "model_version": ent["model_version"],
                    "origin": ent["origin"],
                    "normalization": norm,
                }
            )

        # Document-level multi-label ADE & Indication predictions
        if self.doc_bundle is not None:
            doc_classification = self.doc_bundle.predict_document(raw_text)
        else:
            doc_classification = {
                "ade_present": False,
                "ade_score": 0.0,
                "ade_threshold": 0.5,
                "indication_present": False,
                "indication_score": 0.0,
                "indication_threshold": 0.5,
                "model_version": "doc-unavailable",
                "origin": "supervised_prediction",
            }

        # Stage 4-7: Candidate pairs -> Relation -> Assertion -> Temporal & Outcome
        pairs = generate_candidate_pairs(raw_text, sentences, entities, max_sentence_distance=1)
        relations: list[dict[str, Any]] = []
        for idx, pair in enumerate(pairs, start=1):
            t_ent = pair["target"]
            span_prior = (
                self.doc_bundle.predict_span_is_ade(raw_text, t_ent["start"], t_ent["end"])
                if self.doc_bundle is not None
                else None
            )
            rel = classify_candidate_pair(
                raw_text=raw_text,
                sentences=sentences,
                all_entities=entities,
                pair=pair,
                span_ade_prior=span_prior,
            )
            rel["relation_id"] = f"r{idx}"
            rel["review_state"] = "PENDING"
            relations.append(rel)

        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "run_id": run_id or f"run_{uuid.uuid4().hex[:16]}",
            "status": "completed",
            "pipeline_version": PIPELINE_VERSION,
            "model_versions": {
                "ner": ner_version,
                "doc_classifier": doc_classification["model_version"],
                "relation": "context-hybrid-v1",
                "assertion": "context-rules-v1",
            },
            "duration_ms": duration_ms,
            "sentences": [s.model_dump() for s in sentences],
            "doc_classification": doc_classification,
            "entities": entities,
            "relations": relations,
            "warnings": [
                "Research-only output; extracted relationships represent patient-reported text associations or rule-based inferences, not medically confirmed causation."
            ],
            "requires_human_review": True,
        }
