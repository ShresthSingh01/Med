from __future__ import annotations

import re
from typing import Any, Literal

from ml.data.schemas import SentenceSpan
from ml.models.context_assertion import AssertionLabel, classify_assertion
from ml.models.temporal_outcome import extract_temporal_and_outcome

RelationLabel = Literal[
    "TREATMENT_FOR",
    "PATIENT_REPORTED_ASSOCIATION",
    "NO_RELATION",
    "UNCERTAIN",
]

# Clause splitters used to avoid linking Drug X in clause 1 with Symptom Y in clause 2
_CLAUSE_SPLIT_RE = re.compile(r"(?:,\s*(?:but|however|although|while|whereas|and\s+(?:then\s+)?)|;\s*)")

_TREATMENT_CUES_RE = re.compile(
    r"\b(?:take|taking|took|takes|prescribed|use|using|used|started|on)\b.{0,45}\b(?:for|to treat|to help|for my|for the|against)\b|"
    r"\b(?:treats|treated|helps with|helped with|relief of|prescribed for|indicated for)\b",
    re.IGNORECASE,
)

_ASSOCIATION_CUES_RE = re.compile(
    r"\b(?:gives me|gave me|caused|causes|causing|induced|triggered|made me|makes me|side effect|side effects|"
    r"reaction to|developed|experiencing|experienced|suffered|after starting|after taking|since starting|since taking|"
    r"while taking|while on|from taking|due to)\b",
    re.IGNORECASE,
)

_UNCERTAIN_REL_RE = re.compile(
    r"\b(?:not sure if|wonder if|could .+ cause|might .+ cause|uncertain|possibly caused|maybe from)\b",
    re.IGNORECASE,
)


def _find_sentence(sentences: list[SentenceSpan], start: int, end: int) -> SentenceSpan:
    for s in sentences:
        if start >= s.start and end <= s.end:
            return s
    # Fallback to nearest overlapping sentence
    for s in sentences:
        if not (end <= s.start or start >= s.end):
            return s
    return sentences[0]


def _clause_spans(raw_text: str, sent: SentenceSpan) -> list[tuple[int, int]]:
    clauses: list[tuple[int, int]] = []
    cur = sent.start
    for m in _CLAUSE_SPLIT_RE.finditer(sent.text):
        c_end = sent.start + m.start()
        if c_end > cur:
            clauses.append((cur, c_end))
        cur = sent.start + m.end()
    if sent.end > cur:
        clauses.append((cur, sent.end))
    return clauses or [(sent.start, sent.end)]


def _clause_for_span(clauses: list[tuple[int, int]], start: int, end: int) -> tuple[int, int]:
    for c_s, c_e in clauses:
        if start >= c_s and end <= c_e:
            return c_s, c_e
    for c_s, c_e in clauses:
        if not (end <= c_s or start >= c_e):
            return c_s, c_e
    return clauses[0]


def generate_candidate_pairs(
    raw_text: str,
    sentences: list[SentenceSpan],
    entities: list[dict[str, Any]],
    max_sentence_distance: int = 1,
) -> list[dict[str, Any]]:
    """Pair DRUG entities with DISORDER/SYMPTOM/ADE/FINDING entities within sentence window."""
    drugs = [e for e in entities if e["downstream_label"] == "DRUG"]
    targets = [
        e
        for e in entities
        if e["downstream_label"] in ("ADE", "DISORDER_SYMPTOM", "FINDING_UNRESOLVED")
    ]
    if not drugs or not targets or not sentences:
        return []

    pairs: list[dict[str, Any]] = []
    for d in drugs:
        d_sent = _find_sentence(sentences, d["start"], d["end"])
        for t in targets:
            t_sent = _find_sentence(sentences, t["start"], t["end"])
            dist = abs(d_sent.ordinal - t_sent.ordinal)
            if dist <= max_sentence_distance:
                pairs.append(
                    {
                        "pair_id": f"pair_{len(pairs) + 1}",
                        "drug": d,
                        "target": t,
                        "drug_sentence": d_sent,
                        "target_sentence": t_sent,
                        "sentence_distance": dist,
                        "pairing_rule": "same_sentence" if dist == 0 else f"adjacent_sentence_{dist}",
                    }
                )
    return pairs


def classify_candidate_pair(
    raw_text: str,
    sentences: list[SentenceSpan],
    all_entities: list[dict[str, Any]],
    pair: dict[str, Any],
    span_ade_prior: float | None = None,
    use_assertion_filter: bool = True,
    use_temporal_outcome: bool = True,
) -> dict[str, Any]:
    """Classify a candidate Drug x Symptom pair using deterministic ConText + syntactic rules (+ optional span prior)."""
    drug = pair["drug"]
    target = pair["target"]
    d_sent: SentenceSpan = pair["drug_sentence"]
    t_sent: SentenceSpan = pair["target_sentence"]
    dist: int = pair["sentence_distance"]

    # Determine clause scopes when in same sentence
    clauses = _clause_spans(raw_text, t_sent)
    t_clause = _clause_for_span(clauses, target["start"], target["end"])
    d_clause = _clause_for_span(clauses, drug["start"], drug["end"]) if dist == 0 else None

    # Check if drug clause is governed by a *different* drug vs target clause
    other_drugs_in_target_clause = [
        e
        for e in all_entities
        if e["downstream_label"] == "DRUG"
        and e["entity_id"] != drug["entity_id"]
        and e["start"] >= t_clause[0]
        and e["end"] <= t_clause[1]
    ]
    other_drugs_in_drug_clause = [
        e
        for e in all_entities
        if e["downstream_label"] == "DRUG"
        and e["entity_id"] != drug["entity_id"]
        and dist == 0
        and d_clause is not None
        and e["start"] >= d_clause[0]
        and e["end"] <= d_clause[1]
    ]

    if dist == 0 and d_clause == t_clause:
        ev_start = min(drug["start"], target["start"], t_clause[0])
        ev_end = max(drug["end"], target["end"], t_clause[1])
        # Trim outer whitespace from evidence span
        while ev_start < ev_end and raw_text[ev_start].isspace():
            ev_start += 1
        while ev_end > ev_start and raw_text[ev_end - 1].isspace():
            ev_end -= 1
    else:
        ev_start = t_sent.start
        ev_end = t_sent.end

    evidence_text = raw_text[ev_start:ev_end]

    # Assertion context on the target symptom/disorder
    assertion: AssertionLabel = "PRESENT"
    assertion_cue: str | None = None
    if use_assertion_filter:
        assertion, assertion_cue = classify_assertion(
            raw_text,
            target["start"],
            target["end"],
            t_sent.start,
            t_sent.end,
            drug_text=drug["text"],
        )

    # Temporal & Outcome
    if use_temporal_outcome:
        temp_out = extract_temporal_and_outcome(evidence_text)
    else:
        temp_out = {
            "temporal_relation": "UNCLEAR",
            "temporal_evidence": None,
            "reported_outcome": "UNKNOWN",
            "outcome_evidence": None,
        }

    # Relation decision logic (never fabricate gold labels; explicit origin="rule_based_inference")
    rel_label: RelationLabel
    score: float
    rationale: str

    if target["downstream_label"] == "FINDING_UNRESOLVED":
        rel_label = "UNCERTAIN"
        score = 0.45
        rationale = "Target is Finding (excluded from automatic ADE/indication assignment)."
    elif dist > 0 and other_drugs_in_target_clause:
        rel_label = "NO_RELATION"
        score = 0.86
        rationale = "Target sentence explicitly mentions another governing drug."
    elif dist == 0 and d_clause != t_clause and other_drugs_in_target_clause:
        rel_label = "NO_RELATION"
        score = 0.88
        rationale = "Target clause is governed by a different drug in the sentence."
    elif dist == 0 and d_clause != t_clause and other_drugs_in_drug_clause:
        rel_label = "NO_RELATION"
        score = 0.82
        rationale = "Separate contrasting clause when multiple drugs are present."
    else:
        # Analyze text slice connecting/covering drug + target
        span_window = raw_text[min(d_sent.start, t_sent.start) : max(d_sent.end, t_sent.end)] if dist == 0 else evidence_text
        local_slice = evidence_text

        # Specific ordered pattern: <drug> ... for <target> inside same clause
        drug_for_target = bool(
            dist == 0
            and drug["end"] < target["start"]
            and re.search(
                r"\b(?:for|to treat|helps with|helped with|to relieve|against)\b",
                raw_text[drug["end"] : target["start"]],
                re.IGNORECASE,
            )
        )
        # Or <target> ... treated with <drug>
        target_treated_by_drug = bool(
            dist == 0
            and target["end"] < drug["start"]
            and re.search(
                r"\b(?:treated with|using|taking|took)\b",
                raw_text[target["end"] : drug["start"]],
                re.IGNORECASE,
            )
        )

        has_treat_cue = drug_for_target or target_treated_by_drug or bool(_TREATMENT_CUES_RE.search(local_slice))
        has_assoc_cue = bool(_ASSOCIATION_CUES_RE.search(local_slice))
        has_uncertain_cue = bool(_UNCERTAIN_REL_RE.search(span_window)) or assertion == "HYPOTHETICAL"

        if has_uncertain_cue:
            rel_label = "UNCERTAIN"
            score = 0.58
            rationale = "Hypothetical or uncertain phrasing around medication-symptom link."
        elif assertion in ("PRE_EXISTING", "HISTORICAL"):
            rel_label = "NO_RELATION"
            score = 0.84
            rationale = f"Condition marked as {assertion} prior to or separate from current medication."
        elif has_treat_cue and not has_assoc_cue:
            rel_label = "TREATMENT_FOR"
            score = 0.90
            rationale = "Explicit treatment/indication linguistic cue between drug and condition."
        elif has_assoc_cue and not has_treat_cue:
            rel_label = "PATIENT_REPORTED_ASSOCIATION"
            score = 0.87
            rationale = "Explicit patient-reported attribution or post-exposure cue."
        elif dist == 0 and (d_clause == t_clause or not other_drugs_in_target_clause):
            # Weak syntactic cue in same sentence governed by this drug: combine with supervised span prior
            if span_ade_prior is not None:
                if span_ade_prior >= 0.68:
                    rel_label = "PATIENT_REPORTED_ASSOCIATION"
                    score = round(0.55 + 0.35 * span_ade_prior, 4)
                    rationale = "Same-sentence co-occurrence supported by CADECv2 ADR context prior."
                elif span_ade_prior <= 0.32:
                    rel_label = "TREATMENT_FOR"
                    score = round(0.55 + 0.35 * (1.0 - span_ade_prior), 4)
                    rationale = "Same-sentence co-occurrence supported by CADECv2 indication context prior."
                else:
                    rel_label = "UNCERTAIN"
                    score = 0.50
                    rationale = "Ambiguous co-occurrence without strong syntactic cue."
            else:
                rel_label = "UNCERTAIN"
                score = 0.52
                rationale = "Co-occurrence without explicit attribution or treatment cue."
        else:
            # Cross-sentence (dist == 1) without competing drug: use high-confidence span prior if affirmed
            if span_ade_prior is not None and assertion == "PRESENT":
                if span_ade_prior >= 0.72:
                    rel_label = "PATIENT_REPORTED_ASSOCIATION"
                    score = round(0.55 + 0.30 * span_ade_prior, 4)
                    rationale = "Adjacent-sentence mention with no competing drug and strong CADECv2 ADR context prior."
                elif span_ade_prior <= 0.25:
                    rel_label = "TREATMENT_FOR"
                    score = round(0.55 + 0.30 * (1.0 - span_ade_prior), 4)
                    rationale = "Adjacent-sentence mention with strong CADECv2 indication context prior."
                else:
                    rel_label = "UNCERTAIN"
                    score = 0.52
                    rationale = "Cross-sentence proximity without explicit relational cue."
            else:
                rel_label = "UNCERTAIN"
                score = 0.55
                rationale = "Cross-sentence proximity without explicit relational cue."

    return {
        "pair_id": pair["pair_id"],
        "drug_entity_id": drug["entity_id"],
        "target_entity_id": target["entity_id"],
        "drug_text": drug["text"],
        "target_text": target["text"],
        "label": rel_label,
        "assertion": assertion,
        "assertion_cue": assertion_cue,
        "temporal_relation": temp_out["temporal_relation"],
        "temporal_evidence": temp_out["temporal_evidence"],
        "reported_outcome": temp_out["reported_outcome"],
        "outcome_evidence": temp_out["outcome_evidence"],
        "score": round(float(score), 4),
        "evidence_start": ev_start,
        "evidence_end": ev_end,
        "evidence": evidence_text,
        "pairing_rule": pair["pairing_rule"],
        "rationale": rationale,
        "origin": "rule_based_inference",
        "model_version": "context-hybrid-v1",
    }
