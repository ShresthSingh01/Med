# Architecture — MediSense AI

## 1. System Overview

```
React + TypeScript Showcase UI (Vite + Tailwind + Recharts + React Flow)
        │  HTTPS / JSON (/api/v1/*)
        ▼
FastAPI Backend (Pydantic v2 validation, RBAC, X-Request-ID, zero-raw-text logs)
        ├──► PostgreSQL 16 (Alembic migrations; immutable source docs + audit_events)
        └──► AnalysisOrchestrator (shared single-doc & batch inference engine)
                1. Input validation & immutable raw_text preservation
                2. Offset-preserving sentence segmentation
                3. Biomedical NER (Baseline Lexicon+BIO & CPU Transformer comparator)
                4. Multi-label ADE / Indication document & span role classifiers
                5. Candidate Drug × Symptom/Disorder pair generation
                6. Hybrid ConText + linguistic-feature Relation Classifier
                7. Assertion (PRESENT / NEGATED / HYPOTHETICAL / HISTORICAL / PRE_EXISTING / UNCERTAIN)
                8. Temporal & Outcome extraction (UNCLEAR / UNKNOWN when unsupported)
                9. Local Drug Normalization + Typed Evidence Assembly
```

## 2. Core Design Invariants
1. **Immutable Source Text**: Original discussion strings are never normalized in place; all entity and evidence spans index directly into `raw_text` using zero-based, end-exclusive offsets.
2. **Shared Orchestrator**: `POST /api/v1/analyze` and `POST /api/v1/batch-jobs` call the exact same `AnalysisOrchestrator`.
3. **Provenance Separation**: Source CADECv2 annotations (`gold_cadec`), supervised model predictions (`supervised_prediction`), rule-based context inferences (`rule_based_inference`), and human decisions (`human_reviewed`) are stored and displayed separately.
4. **No Silent Failures**: Missing `.txt` files, offset mismatches, batch document errors, and schema validation failures are logged with structured codes and request/run IDs.
5. **Privacy by Default**: `LOG_RAW_TEXT=false` prevents patient text from appearing in server logs; default analytics exports omit raw text.
