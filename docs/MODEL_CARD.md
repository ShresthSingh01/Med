# Model Card — MediSense AI Pipeline

## 1. Intended Use & Hard Boundaries
- **Intended use**: Research analytics and pharmacovigilance text structuring over authorized patient-discussion corpora (CADECv2) and demonstrator vignettes.
- **Not intended for**: Clinical diagnosis, individualized medical risk scoring, treatment recommendation, or establishing medical causality.
- **Confidence interpretation**: Model probability/score reflects textual label likelihood only—never the probability of clinical causation.

## 2. Models & Inference Components
| Component | Version ID | Type | Supervision Source |
|---|---|---|---|
| Baseline NER | `ner-lexicon-crf-v1` | Train-only lexicon + BIO LogisticRegression | CADECv2 `train.id` (`2,472` docs) |
| Transformer NER | `ner-transformer-v1` | CPU-trained compact Transformer token classifier | CADECv2 `train.id` (`2,472` docs) |
| Document ADE / Indication | `doc-multilabel-tfidf-v1` | Independent TF-IDF + LogisticRegression & LinearSVC | CADECv2 `train.id` (`ade_present`, `indication_present`) |
| Span Role Disambiguator | `span-role-logreg-v1` | Local-window TF-IDF + LogisticRegression | CADECv2 `train.id` (`ADR` vs `Disease/Symptom`) |
| Relation & Context Engine | `context-hybrid-v1` | Deterministic ConText + syntactic cue engine + span-role prior | Rule-based inference (no fabricated `R`/`A`/`M` gold labels) |
| Drug Normalizer | `local-rx-map-v1` | Exact brand/variant dictionary | Curated local map for CADECv2 drugs |

## 3. Limitations & Known Failure Modes
- **Implicit Drug Mentions**: 46.0% of CADECv2 posts omit explicit in-text drug names (relying on forum board context). Free-text inference requires explicit drug mentions for pairwise relations.
- **Discontinuous Spans**: ~8.1% of CADECv2 spans are discontinuous; standard BIO sequence models predict contiguous spans, causing strict-span mismatches on split idioms (e.g., `"knees ... tendonitis in"`).
- **Domain Specificity**: Trained on AskAPatient posts across 5 drug classes; performance on other forums or languages requires separate domain evaluation.
- **Class Imbalance**: Document `ade_present` is heavily skewed (`~93.7%` positive); PR-AUC and per-class F1 are reported alongside threshold tuning on `dev.id` only.
