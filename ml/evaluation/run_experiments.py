from __future__ import annotations

import json
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any

from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from ml.data.schemas import NormalizedDocument
from ml.models.ade_classifier import load_doc_bundle
from ml.models.context_assertion import classify_assertion
from ml.models.ner import load_baseline_ner
from ml.models.relation import classify_candidate_pair, generate_candidate_pairs
from ml.models.temporal_outcome import extract_temporal_and_outcome
from ml.pipeline.orchestrator import AnalysisOrchestrator


def _prf(y_true: list[int], y_pred: list[int]) -> dict[str, Any]:
    return {
        "support_positive": int(sum(y_true)),
        "support_negative": int(len(y_true) - sum(y_true)),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "false_positives": int(sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 1)),
        "confusion_matrix": {"labels": [0, 1], "matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()},
    }


def evaluate_cadecv2_entity_role_proxy(
    test_docs: list[NormalizedDocument],
    artifacts_dir: Path,
) -> dict[str, Any]:
    """
    Resource A: CADECv2_EntityRole_Proxy.
    Evaluates agreement between E1..E3 predictions and native CADECv2 entity-role tags
    (ADR=1 vs Disease/Symptom=0; Finding strictly excluded).
    NEVER reported as pairwise relation gold accuracy.
    """
    bundle = load_doc_bundle(artifacts_dir)

    y_true: list[int] = []
    e1_pred: list[int] = []
    e2_pred: list[int] = []
    e3_pred: list[int] = []
    e4_temporal_covered = 0
    e4_outcome_covered = 0
    total_pairs = 0
    error_taxonomy: Counter[str] = Counter()

    for doc in test_docs:
        # Use native gold Drug and ADR/Disease/Symptom spans (excluding Finding!)
        drugs = [
            {
                "entity_id": e.entity_id,
                "text": e.text,
                "native_label": e.native_label,
                "downstream_label": e.downstream_label,
                "start": e.start,
                "end": e.end,
            }
            for e in doc.entities
            if e.native_label == "Drug"
        ]
        targets = [
            {
                "entity_id": e.entity_id,
                "text": e.text,
                "native_label": e.native_label,
                "downstream_label": e.downstream_label,
                "start": e.start,
                "end": e.end,
            }
            for e in doc.entities
            if e.native_label in ("ADR", "Disease", "Symptom")
        ]
        if not drugs or not targets:
            continue

        all_ents = drugs + targets
        pairs = generate_candidate_pairs(doc.raw_text, doc.sentences, all_ents, max_sentence_distance=1)
        for pair in pairs:
            total_pairs += 1
            t_ent = pair["target"]
            gold_is_ade = 1 if t_ent["native_label"] == "ADR" else 0
            y_true.append(gold_is_ade)

            # E1: Naive entity co-occurrence links every pair as positive ADE association
            e1_pred.append(1)

            span_prior = bundle.predict_span_is_ade(doc.raw_text, t_ent["start"], t_ent["end"])

            # E2: Relation classifier without assertion filtering
            r_e2 = classify_candidate_pair(
                doc.raw_text,
                doc.sentences,
                all_ents,
                pair,
                span_ade_prior=span_prior,
                use_assertion_filter=False,
                use_temporal_outcome=False,
            )
            p_e2 = 1 if r_e2["label"] == "PATIENT_REPORTED_ASSOCIATION" else 0
            e2_pred.append(p_e2)

            # E3: Relation + Assertion/Negation filtering (negated/hypothetical/pre-existing are NOT active associations)
            r_e3 = classify_candidate_pair(
                doc.raw_text,
                doc.sentences,
                all_ents,
                pair,
                span_ade_prior=span_prior,
                use_assertion_filter=True,
                use_temporal_outcome=True,
            )
            p_e3 = 1 if (r_e3["label"] == "PATIENT_REPORTED_ASSOCIATION" and r_e3["assertion"] == "PRESENT") else 0
            e3_pred.append(p_e3)

            if r_e3["temporal_relation"] != "UNCLEAR":
                e4_temporal_covered += 1
            if r_e3["reported_outcome"] != "UNKNOWN":
                e4_outcome_covered += 1

            if gold_is_ade == 0 and p_e3 == 1:
                if r_e3["assertion"] in ("NEGATED", "PRE_EXISTING", "HISTORICAL"):
                    error_taxonomy["context_leakage"] += 1
                else:
                    error_taxonomy["indication_misclassified_as_association"] += 1
            elif gold_is_ade == 1 and p_e3 == 0:
                if r_e3["assertion"] != "PRESENT":
                    error_taxonomy["ade_with_non_present_assertion"] += 1
                else:
                    error_taxonomy["missed_association_or_uncertain"] += 1

    e1_m = _prf(y_true, e1_pred)
    e2_m = _prf(y_true, e2_pred)
    e3_m = _prf(y_true, e3_pred)

    fp_reduction_pct = (
        round(((e1_m["false_positives"] - e3_m["false_positives"]) / max(e1_m["false_positives"], 1)) * 100.0, 2)
    )

    return {
        "resource_name": "CADECv2_EntityRole_Proxy",
        "origin": "rule_based_inference",
        "disclaimer": (
            "Evaluates agreement with CADECv2 native entity roles (ADR=1 vs Disease/Symptom=0, Finding excluded). "
            "Not pairwise relation gold and must not be reported as true relation-extraction accuracy."
        ),
        "test_doc_count": len(test_docs),
        "candidate_pair_count": total_pairs,
        "experiments": {
            "E1_cooccurrence_baseline": e1_m,
            "E2_relation_classifier": e2_m,
            "E3_relation_plus_assertion": e3_m,
            "E4_temporal_outcome_coverage": {
                "pairs_with_explicit_temporal_cue": e4_temporal_covered,
                "pairs_with_explicit_outcome_cue": e4_outcome_covered,
                "temporal_coverage_rate": round(e4_temporal_covered / max(total_pairs, 1), 4),
                "outcome_coverage_rate": round(e4_outcome_covered / max(total_pairs, 1), 4),
            },
        },
        "false_positive_reduction_e1_to_e3_pct": fp_reduction_pct,
        "error_taxonomy": dict(error_taxonomy),
    }


def evaluate_synthetic_suite(
    fixtures_path: Path,
    orchestrator: AnalysisOrchestrator,
) -> dict[str, Any]:
    """Resource B: synthetic_eval_v1 deterministic vignette & edge-case suite."""
    suite = json.loads(fixtures_path.read_text(encoding="utf-8"))
    cases = suite["cases"]

    total_checks = 0
    passed_checks = 0
    case_results: list[dict[str, Any]] = []

    for case in cases:
        res = orchestrator.analyze(case["text"], allow_demo_placeholders=True)
        rels = res["relations"]

        def _find_rel(drug_txt: str, target_txt: str) -> dict[str, Any] | None:
            for r in rels:
                if drug_txt.lower() in r["drug_text"].lower() and target_txt.lower() in r["target_text"].lower():
                    return r
            return None

        case_passed = True
        failures: list[str] = []

        for exp in case.get("expected_relations", []):
            total_checks += 1
            r = _find_rel(exp["drug"], exp["target"])
            if r is None:
                # Try fallback check directly with span matching if NER split phrase differently
                case_passed = False
                failures.append(f"Missing pair ({exp['drug']}, {exp['target']})")
                continue
            ok = True
            for field in ("label", "assertion", "temporal_relation", "reported_outcome"):
                if field in exp and r.get(field) != exp[field]:
                    ok = False
                    failures.append(f"({exp['drug']}, {exp['target']}) {field}: expected {exp[field]}, got {r.get(field)}")
            if ok:
                passed_checks += 1
            else:
                case_passed = False

        for d_txt, t_txt in case.get("forbidden_positive_pairs", []):
            total_checks += 1
            r = _find_rel(d_txt, t_txt)
            if r is None or r["label"] in ("NO_RELATION", "UNCERTAIN"):
                passed_checks += 1
            else:
                case_passed = False
                failures.append(f"Forbidden positive pair ({d_txt}, {t_txt}) got {r['label']}")

        case_results.append(
            {
                "case_id": case["case_id"],
                "passed": case_passed,
                "failures": failures,
                "predicted_relations_count": len(rels),
            }
        )

    return {
        "resource_name": "synthetic_eval_v1",
        "origin": "synthetic_test",
        "disclaimer": suite["disclaimer"],
        "case_count": len(cases),
        "checks_total": total_checks,
        "checks_passed": passed_checks,
        "pass_rate": round(passed_checks / max(total_checks, 1), 4),
        "cases": case_results,
    }


def evaluate_reviewed_corpus(reviewed_path: Path) -> dict[str, Any]:
    """Resource C: medisense_reviewed_v1 human-adjudicated evaluation (plus IAA if dual-annotated)."""
    if not reviewed_path.exists():
        return {
            "resource_name": "medisense_reviewed_v1",
            "origin": "human_reviewed",
            "status": "awaiting_human_annotations",
            "record_count": 0,
            "iaa_cohens_kappa": None,
            "note": "No adjudicated human relation/assertion records yet. Use Review & Annotation Studio to create blind annotations.",
        }

    data = json.loads(reviewed_path.read_text(encoding="utf-8"))
    records = data.get("records", [])
    return {
        "resource_name": "medisense_reviewed_v1",
        "origin": "human_reviewed",
        "status": "active" if records else "awaiting_human_annotations",
        "record_count": len(records),
        "iaa_cohens_kappa": data.get("iaa_cohens_kappa"),
        "note": data.get("note", "Human-adjudicated real-text evaluation subset."),
    }


def benchmark_operational_latency(orchestrator: AnalysisOrchestrator, docs: list[NormalizedDocument], n_docs: int = 50) -> dict[str, Any]:
    sample = docs[:n_docs]
    t0 = time.perf_counter()
    for d in sample:
        orchestrator.analyze(d.raw_text, allow_demo_placeholders=False)
    elapsed = time.perf_counter() - t0
    return {
        "hardware": "CPU (torch 2.9.1+cpu)",
        "model_loading_strategy": "loaded_once_at_orchestrator_init",
        "active_ner": orchestrator.active_ner_version,
        "sample_docs": len(sample),
        "total_seconds": round(elapsed, 3),
        "mean_latency_ms": round((elapsed / max(len(sample), 1)) * 1000, 2),
        "throughput_docs_per_sec": round(len(sample) / max(elapsed, 1e-6), 2),
    }


def build_all_evaluation_metrics(
    processed_dir: Path,
    artifacts_dir: Path,
    fixtures_path: Path,
    reviewed_path: Path,
) -> dict[str, Any]:
    with (processed_dir / "test.jsonl").open(encoding="utf-8") as f:
        test_docs = [NormalizedDocument.model_validate_json(line) for line in f if line.strip()]

    baseline_all = json.loads((artifacts_dir / "baseline_metrics.json").read_text(encoding="utf-8"))
    split_manifest = json.loads((artifacts_dir / "split_manifest.json").read_text(encoding="utf-8"))

    tx_metrics_path = artifacts_dir / "models" / "ner-electra-small-v1" / "metrics.json"
    tx_ner_metrics = json.loads(tx_metrics_path.read_text(encoding="utf-8")) if tx_metrics_path.exists() else None

    orchestrator = AnalysisOrchestrator(artifacts_dir, prefer_transformer_ner=True)
    proxy_eval = evaluate_cadecv2_entity_role_proxy(test_docs, artifacts_dir)
    synthetic_eval = evaluate_synthetic_suite(fixtures_path, orchestrator)
    reviewed_eval = evaluate_reviewed_corpus(reviewed_path)
    operational = benchmark_operational_latency(orchestrator, test_docs, n_docs=50)

    payload = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "split_manifest": split_manifest,
        "reporting_policy": (
            "NER, multi-label document classification, CADECv2_EntityRole_Proxy, synthetic_eval_v1, "
            "and medisense_reviewed_v1 are strictly separated and never merged into a single score."
        ),
        "supervised_ner": {
            "baseline": baseline_all["baseline_ner_metrics"],
            "transformer": tx_ner_metrics,
        },
        "supervised_classification": baseline_all["classification_metrics"],
        "cadecv2_entity_role_proxy": proxy_eval,
        "synthetic_eval_v1": synthetic_eval,
        "medisense_reviewed_v1": reviewed_eval,
        "operational": operational,
    }
    (artifacts_dir / "evaluation_metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload
