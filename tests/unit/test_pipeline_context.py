from __future__ import annotations

from pathlib import Path

from ml.models.context_assertion import classify_assertion
from ml.models.normalization import normalize_drug_mention
from ml.models.relation import classify_candidate_pair, generate_candidate_pairs
from ml.models.temporal_outcome import extract_temporal_and_outcome
from ml.data.preprocessing import segment_sentences
from ml.pipeline.orchestrator import AnalysisOrchestrator


def test_prd_section_5_1_acceptance_vignette() -> None:
    text = "I take Drug X for migraines, but Drug Y gives me dizziness. I had headaches before starting Drug Y."
    orch = AnalysisOrchestrator(Path(r"d:\SIG_Project\artifacts"), prefer_transformer_ner=False)
    res = orch.analyze(text, ner_backend="baseline", allow_demo_placeholders=True)

    # Check offset integrity on every entity
    for ent in res["entities"]:
        assert text[ent["start"] : ent["end"]] == ent["text"]

    drugs = {e["text"] for e in res["entities"] if e["downstream_label"] == "DRUG"}
    assert "Drug X" in drugs
    assert "Drug Y" in drugs

    def _find_rel(drug_sub: str, target_sub: str) -> dict | None:
        for r in res["relations"]:
            if drug_sub in r["drug_text"] and target_sub in r["target_text"]:
                assert text[r["evidence_start"] : r["evidence_end"]] == r["evidence"]
                return r
        return None

    r_treat = _find_rel("Drug X", "migraines")
    assert r_treat is not None
    assert r_treat["label"] == "TREATMENT_FOR"
    assert r_treat["assertion"] == "PRESENT"

    r_ade = _find_rel("Drug Y", "dizziness")
    assert r_ade is not None
    assert r_ade["label"] == "PATIENT_REPORTED_ASSOCIATION"
    assert r_ade["assertion"] == "PRESENT"

    r_pre = _find_rel("Drug Y", "headaches")
    assert r_pre is not None
    assert r_pre["assertion"] == "PRE_EXISTING"
    assert r_pre["temporal_relation"] == "BEFORE_MEDICATION"


def test_assertion_edge_cases() -> None:
    # Negated
    t_neg = "I started Cymbalta and had no nausea at all."
    s_neg = segment_sentences(t_neg)[0]
    lbl, cue = classify_assertion(t_neg, t_neg.index("nausea"), t_neg.index("nausea") + 6, s_neg.start, s_neg.end)
    assert lbl == "NEGATED"
    assert cue is not None

    # Pseudo-negation ("no longer" does NOT negate the following clause or target incorrectly)
    t_pneg = "I had no longer mild pain, and nausea worsened."
    s_pneg = segment_sentences(t_pneg)[0]
    lbl2, _ = classify_assertion(t_pneg, t_pneg.index("nausea"), t_pneg.index("nausea") + 6, s_pneg.start, s_pneg.end)
    assert lbl2 == "PRESENT"

    # Hypothetical
    t_hyp = "Could this cause dizziness?"
    s_hyp = segment_sentences(t_hyp)[0]
    lbl3, _ = classify_assertion(t_hyp, t_hyp.index("dizziness"), t_hyp.index("dizziness") + 9, s_hyp.start, s_hyp.end)
    assert lbl3 == "HYPOTHETICAL"

    # Historical
    t_hist = "Years ago I used to have insomnia."
    s_hist = segment_sentences(t_hist)[0]
    lbl4, _ = classify_assertion(t_hist, t_hist.index("insomnia"), t_hist.index("insomnia") + 8, s_hist.start, s_hist.end)
    assert lbl4 == "HISTORICAL"


def test_temporal_and_outcome_never_fabricate() -> None:
    out_empty = extract_temporal_and_outcome("I take Drug X and feel dizziness.")
    assert out_empty["temporal_relation"] == "UNCLEAR"
    assert out_empty["temporal_evidence"] is None
    assert out_empty["reported_outcome"] == "UNKNOWN"
    assert out_empty["outcome_evidence"] is None

    out_stopped = extract_temporal_and_outcome("After starting Cozaar I stopped taking it and my rash improved.")
    assert out_stopped["temporal_relation"] == "AFTER_MEDICATION"
    assert out_stopped["reported_outcome"] == "MEDICATION_STOPPED"


def test_missing_cue_does_not_fabricate_no_relation() -> None:
    text = "I mentioned Cymbalta and fatigue in passing."
    sents = segment_sentences(text)
    ents = [
        {"entity_id": "e1", "text": "Cymbalta", "downstream_label": "DRUG", "start": 12, "end": 20},
        {"entity_id": "e2", "text": "fatigue", "downstream_label": "DISORDER_SYMPTOM", "start": 25, "end": 32},
    ]
    pairs = generate_candidate_pairs(text, sents, ents)
    rel = classify_candidate_pair(text, sents, ents, pairs[0], span_ade_prior=0.50)
    assert rel["label"] == "UNCERTAIN"


def test_drug_normalization_preserves_unresolved() -> None:
    res_known = normalize_drug_mention("Cymbalta")
    assert res_known["canonical_name"] == "duloxetine"
    assert res_known["mapping_status"] == "RESOLVED"

    res_unknown = normalize_drug_mention("InvestigationalX-99")
    assert res_unknown["canonical_name"] is None
    assert res_unknown["mapping_status"] == "UNRESOLVED"
