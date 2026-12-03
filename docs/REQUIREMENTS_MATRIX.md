# Requirements Traceability Matrix — MediSense AI

| ID | Requirement | Implementing Module(s) | Verification Test(s) |
|---|---|---|---|
| M-01 / FR-01 | Dataset ingestion & bounded text submit | `ml/data/cadec_adapter.py`, `backend/app/api/analyze.py` | `test_cadec_adapter.py`, `test_api_contract.py` |
| FR-02 | Preserve original text & exact offsets | `ml/data/preprocessing.py`, `ml/pipeline/orchestrator.py` | `test_cadec_adapter.py`, `test_pipeline_context.py` |
| FR-03 | Entity extraction with metadata & offsets | `ml/models/ner.py`, `ml/pipeline/orchestrator.py` | `test_ner_baseline.py`, `test_pipeline_context.py` |
| FR-04 | Plausible Drug × Symptom candidate pairs | `ml/models/relation.py` | `test_pipeline_context.py` |
| FR-05 | Pairwise relation classification | `ml/models/relation.py` | `test_pipeline_context.py`, `synthetic_eval_v1` |
| FR-06 | Assertion classification (6 classes) | `ml/models/context_assertion.py` | `test_pipeline_context.py`, `synthetic_eval_v1` |
| FR-07 | Temporal & outcome extraction (null/UNKNOWN safe) | `ml/models/temporal_outcome.py` | `test_pipeline_context.py` |
| FR-08 | Evidence highlight spans | `ml/pipeline/orchestrator.py`, `AnalysisResultsView.tsx` | `test_e2e_flow.py`, browser QA |
| FR-09 | Model confidence vs causal certainty notice | `frontend/src/components/ResearchBanner.tsx`, `EvaluationPage.tsx` | `test_api_contract.py`, browser QA |
| FR-10 | Blind annotation, review & immutable audit | `backend/app/api/reviews.py`, `ReviewQueuePage.tsx` | `test_e2e_flow.py`, `test_reviews.py` |
| FR-11 | Separated versioned model evaluation | `ml/evaluation/run_experiments.py`, `EvaluationPage.tsx` | `test_evaluation_separation.py` |
| FR-12 | Persisted backend-computed analytics | `backend/app/api/analytics.py`, `OverviewPage.tsx`, `TrendsPage.tsx` | `test_e2e_flow.py` |
| FR-13 | Provenance-aware permissioned export | `backend/app/api/analytics.py`, `backend/app/core/auth.py` | `test_api_contract.py` |
| FR-14 | Request IDs, batch error logging, zero raw-text logs | `backend/app/main.py`, `backend/app/api/batch_jobs.py` | `test_api_contract.py` |
