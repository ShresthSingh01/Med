from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from sklearn.metrics import cohen_kappa_score
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.database.models import (
    AnalysisRun,
    AnnotationAdjudication,
    Assertion,
    BlindAnnotationSubmission,
    BlindAnnotationTask,
    DatasetSource,
    Document,
    Entity,
    Relation,
    Review,
)


def compute_analytics_summary(
    db: Session,
    source_type: str | None = None,
    model_version: str | None = None,
) -> dict[str, Any]:
    doc_q = db.query(Document)
    run_q = db.query(AnalysisRun).join(Document, AnalysisRun.document_id == Document.document_id)
    rel_q = (
        db.query(Relation, Assertion, Document, AnalysisRun)
        .join(Assertion, Assertion.relation_id == Relation.relation_id)
        .join(Document, Document.document_id == Relation.document_id)
        .join(AnalysisRun, AnalysisRun.run_id == Relation.run_id)
    )

    if source_type:
        doc_q = doc_q.filter(Document.source_type == source_type)
        run_q = run_q.filter(Document.source_type == source_type)
        rel_q = rel_q.filter(Document.source_type == source_type)
    if model_version:
        rel_q = rel_q.filter(Relation.model_version == model_version)

    total_docs = doc_q.count()
    total_runs = run_q.count()
    total_entities = db.query(Entity).count()

    rows = rel_q.all()
    rel_counts: Counter[str] = Counter()
    assertion_counts: Counter[str] = Counter()
    review_counts: Counter[str] = Counter()
    temporal_counts: Counter[str] = Counter()
    outcome_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str, str]] = Counter()
    source_breakdown: Counter[str] = Counter()
    board_breakdown: Counter[str] = Counter()
    daily_counts: Counter[str] = Counter()

    for rel, ass, doc, run in rows:
        # Use effective adjudicated/reviewed label if ACCEPTED/CORRECTED, else predicted label
        eff_label = rel.label
        latest_rev = (
            db.query(Review)
            .filter(Review.relation_id == rel.relation_id)
            .order_by(Review.created_at.desc())
            .first()
        )
        if latest_rev and latest_rev.decision in ("ACCEPT", "CORRECT"):
            eff_label = latest_rev.corrected_label

        rel_counts[eff_label] += 1
        assertion_counts[ass.assertion_label] += 1
        review_counts[rel.review_state] += 1
        temporal_counts[ass.temporal_label] += 1
        outcome_counts[ass.outcome_label] += 1
        source_breakdown[doc.source_type] += 1
        board_breakdown[doc.board_category or "MANUAL_INPUT"] += 1
        day_key = run.created_at.strftime("%Y-%m-%d")
        daily_counts[day_key] += 1
        pair_counts[(rel.drug_text, rel.target_text, eff_label)] += 1

    top_pairs = [
        {
            "drug": d,
            "target": t,
            "label": lbl,
            "count": cnt,
            "denominator_relations": len(rows),
        }
        for (d, t, lbl), cnt in pair_counts.most_common(12)
    ]

    sources = db.query(DatasetSource).all()
    return {
        "totals": {
            "documents": total_docs,
            "analysis_runs": total_runs,
            "entities": total_entities,
            "relations": len(rows),
            "pending_reviews": review_counts.get("PENDING", 0),
            "reviewed_relations": len(rows) - review_counts.get("PENDING", 0),
        },
        "relation_breakdown": dict(rel_counts),
        "assertion_breakdown": dict(assertion_counts),
        "temporal_breakdown": dict(temporal_counts),
        "outcome_breakdown": dict(outcome_counts),
        "review_state_breakdown": dict(review_counts),
        "source_breakdown": dict(source_breakdown),
        "board_breakdown": dict(board_breakdown),
        "timeline": [{"date": k, "relations": v} for k, v in sorted(daily_counts.items())],
        "top_pairs": top_pairs,
        "dataset_sources": [
            {
                "name": s.name,
                "version": s.version,
                "licence": s.licence,
                "url_or_doi": s.url_or_doi,
            }
            for s in sources
        ],
        "caveats": [
            "Counts reflect persisted analysis runs in this database, not clinical incidence or causal risk.",
            "Patient-reported associations require qualified human review before research synthesis.",
        ],
    }


def compute_graph_relations(
    db: Session,
    include_unreviewed: bool = False,
    include_uncertain: bool = False,
    include_rejected: bool = False,
    relation_label: str | None = None,
) -> dict[str, Any]:
    rows = (
        db.query(Relation, Assertion, Document)
        .join(Assertion, Assertion.relation_id == Relation.relation_id)
        .join(Document, Document.document_id == Relation.document_id)
        .all()
    )

    edge_agg: dict[tuple[str, str, str], dict[str, Any]] = {}
    drug_nodes: set[str] = set()
    target_nodes: set[str] = set()

    for rel, ass, doc in rows:
        if not include_unreviewed and rel.review_state == "PENDING":
            continue
        if not include_rejected and rel.review_state == "REJECTED":
            continue

        latest_rev = (
            db.query(Review)
            .filter(Review.relation_id == rel.relation_id)
            .order_by(Review.created_at.desc())
            .first()
        )
        eff_label = latest_rev.corrected_label if (latest_rev and latest_rev.decision in ("ACCEPT", "CORRECT")) else rel.label
        eff_assertion = latest_rev.corrected_assertion if (latest_rev and latest_rev.decision in ("ACCEPT", "CORRECT")) else ass.assertion_label

        if not include_uncertain and eff_label == "UNCERTAIN":
            continue
        if relation_label and eff_label != relation_label:
            continue

        d_key = rel.drug_text.strip()
        t_key = rel.target_text.strip()
        drug_nodes.add(d_key)
        target_nodes.add(t_key)

        key = (d_key.lower(), t_key.lower(), eff_label)
        if key not in edge_agg:
            edge_agg[key] = {
                "edge_id": f"edge_{len(edge_agg) + 1}",
                "drug": d_key,
                "target": t_key,
                "label": eff_label,
                "assertions": Counter(),
                "review_states": Counter(),
                "source_types": set(),
                "evidence_count": 0,
                "evidences": [],
            }
        bucket = edge_agg[key]
        bucket["assertions"][eff_assertion] += 1
        bucket["review_states"][rel.review_state] += 1
        bucket["source_types"].add(doc.source_type)
        bucket["evidence_count"] += 1
        if len(bucket["evidences"]) < 5:
            bucket["evidences"].append(
                {
                    "relation_id": rel.relation_id,
                    "source_doc_key": doc.source_doc_key,
                    "quote": rel.evidence,
                    "assertion": eff_assertion,
                    "review_state": rel.review_state,
                    "score": rel.score,
                    "origin": rel.origin,
                }
            )

    nodes = [
        {"id": f"drug:{d}", "label": d, "node_type": "DRUG"} for d in sorted(drug_nodes)
    ] + [
        {"id": f"target:{t}", "label": t, "node_type": "SYMPTOM_DISORDER"} for t in sorted(target_nodes)
    ]

    edges = [
        {
            "edge_id": v["edge_id"],
            "source": f"drug:{v['drug']}",
            "target": f"target:{v['target']}",
            "drug": v["drug"],
            "target": v["target"],
            "label": v["label"],
            "evidence_count": v["evidence_count"],
            "assertions": dict(v["assertions"]),
            "review_states": dict(v["review_states"]),
            "source_types": sorted(v["source_types"]),
            "evidences": v["evidences"],
        }
        for v in edge_agg.values()
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "filters_applied": {
            "include_unreviewed": include_unreviewed,
            "include_uncertain": include_uncertain,
            "include_rejected": include_rejected,
            "relation_label": relation_label,
        },
        "semantic_notice": "Edges represent extracted or human-reviewed textual relationships, not confirmed medical causation.",
    }


def compute_blind_annotation_iaa(db: Session) -> dict[str, Any]:
    """Compute inter-annotator agreement (Cohen's kappa) over dual-annotated blind tasks."""
    tasks = db.query(BlindAnnotationTask).all()
    pair_a: list[str] = []
    pair_b: list[str] = []
    ass_a: list[str] = []
    ass_b: list[str] = []

    for t in tasks:
        subs = sorted(t.submissions, key=lambda s: s.created_at)
        if len(subs) >= 2:
            pair_a.append(subs[0].relation_label)
            pair_b.append(subs[1].relation_label)
            ass_a.append(subs[0].assertion_label)
            ass_b.append(subs[1].assertion_label)

    rel_kappa = None
    ass_kappa = None
    if len(pair_a) >= 2:
        if len(set(pair_a) | set(pair_b)) > 1:
            rel_kappa = round(float(cohen_kappa_score(pair_a, pair_b)), 4)
        else:
            rel_kappa = 1.0
        if len(set(ass_a) | set(ass_b)) > 1:
            ass_kappa = round(float(cohen_kappa_score(ass_a, ass_b)), 4)
        else:
            ass_kappa = 1.0

    adjudicated_count = db.query(AnnotationAdjudication).count()
    return {
        "total_tasks": len(tasks),
        "dual_annotated_count": len(pair_a),
        "adjudicated_count": adjudicated_count,
        "relation_cohens_kappa": rel_kappa,
        "assertion_cohens_kappa": ass_kappa,
    }
