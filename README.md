<div align="center">

# MediSense AI

### Context-Aware Extraction & Analysis of Patient-Reported Adverse Drug Events

![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-2.9_CPU-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![React](https://img.shields.io/badge/React-19_%2B_TypeScript-3178C6?style=flat-square&logo=react&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Dataset](https://img.shields.io/badge/CADECv2-CC_BY_4.0-0F766E?style=flat-square)

*Converting unstructured patient medication discussions into offset-preserved, uncertainty-aware, evidence-linked structured records—without claiming clinical diagnosis or proven causality.*

</div>

---

> [!IMPORTANT]
> **RESEARCH-ONLY NOTICE:** MediSense AI analyzes text solely for pharmacovigilance research and information organization. It does **not** diagnose patients, provide medical advice, determine whether a medicine caused an event, or recommend treatment changes. Model confidence scores indicate textual label likelihood, never clinical causality.

---

## Why MediSense AI?

Informal patient health discussions frequently mention medicines and symptoms in the same post for completely different reasons:

> *"I take **Drug X** for **migraines**, but **Drug Y** gives me **dizziness**. I had **headaches** before starting **Drug Y**."*

Naive keyword or entity co-occurrence pipelines link **Drug X → dizziness** and **Drug Y → headaches** as false adverse reactions. MediSense AI separates these using:
1. **Supervised Biomedical NER** (`Drug`, `ADR`, `Disease`, `Symptom`, `Finding`) with exact zero-based character offsets.
2. **Independent Multi-Label Document & Span-Role Classification** (`ade_present` vs. `indication_present`, allowing both to be positive).
3. **Deterministic ConText & Linguistic-Feature Hybrid Engine** for pairwise relations (`TREATMENT_FOR`, `PATIENT_REPORTED_ASSOCIATION`, `NO_RELATION`, `UNCERTAIN`), assertion status (`PRESENT`, `NEGATED`, `HYPOTHETICAL`, `HISTORICAL`, `PRE_EXISTING`, `UNCERTAIN`), temporal cues, and reported outcomes.
4. **Immutable Human Review & Blind Annotation Studio** preserving original predictions alongside reviewer corrections and dual-annotator Cohen's $\kappa$ agreement.

---

## System Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript UI\n(Tailwind • Recharts • React Flow)"] -->|/api/v1/* JSON| API["FastAPI Backend\n(RBAC • X-Request-ID • Zero Raw-Text Logs)"]
    API --> DB[("PostgreSQL 16\n(Alembic Migrations • Audit Events)")]
    API --> ORCH["Shared AnalysisOrchestrator\n(Single-Doc & Async Batch)"]

    subgraph NLP["9-Stage Deterministic + Supervised Pipeline"]
        direction TB
        S1["1. Validation & Immutable Raw Text"] --> S2["2. Offset-Preserving Sentence Splitter"]
        S2 --> S3["3. NER (Electra-Small / Lexicon+BIO)"]
        S3 --> S4["4. Multi-Label Doc & Span-Role Models"]
        S4 --> S5["5. Drug × Symptom Pair Generator"]
        S5 --> S6["6. ConText Hybrid Relation & Assertion Engine"]
        S6 --> S7["7. Temporal, Outcome & Local Drug Normalization"]
    end

    ORCH --> NLP
```

---

## Empirical CADECv2 Audit & Zero-Fabrication Policy

Raw CADECv2 files ([CSIRO DAP 2024](https://doi.org/10.25919/3v5b-k950), CC BY 4.0) under `data/data/data/` remain strictly read-only. Before training any model, [prepare_data.py](scripts/prepare_data.py) and [cadec_adapter.py](ml/data/cadec_adapter.py) audit and reconcile every record:

| Audit Metric | Verified Count | Handling in Pipeline |
|---|---:|---|
| Raw `.ann` annotation files | **3,548** | Parsed across 25 drug-board prefixes (`CYMBALTA`, `NEXIUM`, `PPIS`, `ANTIHYPERTENSIVES`, `DICLOFENAC`) |
| Matched `.txt` + `.ann` documents | **3,530** | Split via supplied manifest: **Train = 2,472**, **Dev = 350**, **Test = 708** (`0` cross-split overlap) |
| Orphan `.ann` files (missing `.txt`) | **18** | Quarantined and logged in `data/processed/audit_report.json` (`13` train, `4` dev, `1` test) |
| Total `T` entity spans (matched docs) | **32,441** | `ADR`: 23,428 • `Drug`: 4,955 • `Symptom`: 2,131 • `Disease`: 1,568 • `Finding`: 359 |
| Discontinuous `;`-separated spans | **2,624** | Stored as ordered `segments` arrays (handling unsorted BRAT bounds) |
| CRLF / LF offset reconciliations | **246** | Mapped from LF annotation coordinates back to immutable `raw_text` indices (`2` source typos flagged) |
| Pairwise `R` / Assertion `A`/`M` tags | **0** | **Never fabricated.** Handled via deterministic ConText hybrid rules (`rule_based_inference`) |

### Entity Schema Mapping

| CADECv2 Native | Downstream Schema | Role Supervision |
|---|---|---|
| `Drug` | `DRUG` | Medication mention (with local brand → generic normalization in [normalization.py](ml/models/normalization.py)) |
| `ADR` | `ADE` | Adverse drug reaction supervision (`ade_present`) |
| `Disease` / `Symptom` | `DISORDER_SYMPTOM` | Indication / non-ADE supervision (`indication_present`) |
| `Finding` | `FINDING_UNRESOLVED` | Isolated separately; never automatically treated as confirmed ADE or indication |

---

## Strictly Separated Evaluation Results

Per project methodology, **supervised NER**, **multi-label classification**, **entity-role proxy**, **synthetic vignettes**, and **human-reviewed annotations** are evaluated and reported separately—never collapsed into one misleading accuracy. All metrics below come directly from [evaluation_metrics.json](artifacts/evaluation_metrics.json) on frozen `CADECv2 test.id` (`708` docs).

### 1. Supervised Biomedical NER (Strict Exact Span + Exact Label)

| Model | Schema | Micro Precision | Micro Recall | Micro F1 | Contiguous-Only F1 | Drug F1 | ADR F1 |
|---|---|---:|---:|---:|---:|---:|---:|
| `ner-lexicon-bio-v1` (Baseline) | Native 5-class | 0.5866 | 0.6337 | **0.6093** | 0.6303 | 0.8917 | 0.5868 |
| `ner-electra-small-v1` (CPU Transformer) | Native 5-class | 0.6188 | 0.6951 | **0.6548** | **0.6734** | **0.9007** | **0.6372** |
| `ner-lexicon-bio-v1` (Baseline) | Downstream 4-class | 0.5914 | 0.6410 | **0.6152** | — | 0.8917 | 0.5868 |
| `ner-electra-small-v1` (CPU Transformer) | Downstream 4-class | — | — | **0.6552** | — | — | — |

> **Operational CPU Benchmark (`torch 2.9.1+cpu`):** Mean end-to-end latency **56.08 ms/doc** (**17.5 docs/sec**) using `ner-electra-small-v1` loaded once at startup.

### 2. Supervised Multi-Label Document & Span-Role Classification (`test.id`, N=708)

| Task / Model (`doc-multilabel-tfidf-logreg-v1` & `span-role-logreg-v1`) | Pos / Neg Support | Threshold (Dev) | Precision | Recall | F1 | PR-AUC | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Document `ade_present`** (`ADR`) | 669 / 39 | 0.425 | 0.9719 | 0.9836 | **0.9777** | 0.9873 | 0.8954 |
| **Document `indication_present`** (`Disease`/`Symptom`) | 300 / 408 | 0.500 | 0.6977 | 0.8233 | **0.7554** | 0.7939 | 0.8473 |
| **Span Role** (`ADR` vs. `Disease`/`Symptom`, `Finding` excluded) | 4,737 / 717 | 0.275 | 0.9444 | 0.9574 | **0.9508** | 0.9885 | 0.9331 |

### 3. Separated Relation & Context Resources (`CADECv2_EntityRole_Proxy`, `synthetic_eval_v1`, `medisense_reviewed_v1`)

- **Resource A — `CADECv2_EntityRole_Proxy`** (`2,368` in-window `Drug` × `ADR/Disease/Symptom` pairs on `test.id`; *evaluates entity-role agreement only, never reported as pairwise relation gold*):
  - **E1 (Co-occurrence baseline):** Precision `0.7745` | Recall `1.0000` | False Positives: **534**
  - **E2 (+ Hybrid relation classifier):** Precision `0.9444` | Recall `0.6396` | False Positives: **69**
  - **E3 (+ ConText assertion/negation):** Precision **`0.9503`** | Recall `0.5840` | False Positives: **56** (**89.51% reduction in false associations** vs. E1)
- **Resource B — `synthetic_eval_v1`** ([clinical_vignettes_v1.json](tests/fixtures/clinical_vignettes_v1.json)): **13 / 14 checks passed (92.86%)** across PRD Section 5.1, negation, pseudo-negation, hypothetical, historical, pre-existing, temporal, and outcome vignettes.
- **Resource C — `medisense_reviewed_v1`**: Built-in **Blind Annotation & Adjudication Studio** hiding model predictions during independent dual annotation, computing Cohen's $\kappa$, and excluding `test.id` from training exports.

---

## Application Showcase & API

### Frontend Workspaces (`React 19 + TypeScript + Tailwind v4`)
| Page | Purpose |
|---|---|
| **Overview** | Live PostgreSQL totals, dataset provenance card, relation label breakdown, and admin CADECv2 dev batch runner |
| **Discussion Analyzer** | Bounded text submission (`≤10,000` chars), sample selector (CADECv2 Dev vs. Synthetic Demo), interactive span & evidence highlighter, drug normalization pills |
| **Knowledge Graph** | `@xyflow/react` Drug ↔ Symptom graph hiding unreviewed, uncertain, and rejected edges by default, with click-to-inspect source quotes |
| **Trend Analytics** | Time & drug-board breakdowns, exact denominators, reporting-bias caveat panel, and provenance-tagged CSV/JSON export (raw text omitted by default) |
| **Model Evaluation** | Strictly separated performance cards for NER, Multi-Label Classification, E1→E3 Proxy Ablation, Synthetic Suite, and Human-Reviewed IAA |
| **Review & Blind Studio** | Immutable prediction review queue (`ACCEPT`/`REJECT`/`CORRECT`) + Blind dual-annotation & adjudication workflow |

### Core `/api/v1` Endpoints
- `POST /api/v1/analyze` • `POST /api/v1/batch-jobs` • `GET /api/v1/batch-jobs/{job_id}`
- `GET /api/v1/reports/{run_id}` • `DELETE /api/v1/reports/{run_id}` (retention deletion for `manual_demo` only)
- `GET /api/v1/analytics/summary` • `GET /api/v1/analytics/relations` • `GET /api/v1/analytics/export`
- `GET /api/v1/models/metrics` • `GET /api/v1/samples` • `POST /api/v1/auth/session`
- `GET /api/v1/reviews/queue` • `POST /api/v1/reviews` • `GET /api/v1/annotations/tasks` • `POST /api/v1/annotations/tasks/{task_id}/submit` • `POST /api/v1/annotations/tasks/{task_id}/adjudicate`

---

## Project Structure

```text
SIG_Project/
├── backend/
│   ├── alembic/                 # PostgreSQL schema migrations
│   └── app/
│       ├── api/                 # Versioned /api/v1 FastAPI routers
│       ├── core/                # Settings & role-based HMAC session auth
│       ├── database/            # SQLAlchemy 2.0 ORM models & connection
│       ├── schemas/             # Pydantic v2 request/response contracts
│       └── services/            # Orchestrator singleton, persistence & analytics
├── ml/
│   ├── data/                    # CADECv2 BRAT adapter, sentence splitter, splits
│   ├── models/                  # NER (baseline & electra-small), ADE/indication, ConText, relation, normalization
│   ├── pipeline/                # Shared AnalysisOrchestrator
│   └── evaluation/              # Separated E1–E4, proxy, synthetic & latency suite
├── frontend/
│   └── src/
│       ├── components/          # ResearchBanner, ProvenanceBadge, AnalysisResultsView
│       ├── pages/               # Overview, Analyzer, KnowledgeGraph, Trends, Evaluation, ReviewQueue
│       ├── services/            # Typed API client
│       └── types/               # TypeScript contracts
├── scripts/                     # prepare_data, train_baselines, train_transformer, evaluate_all
├── tests/                       # unit/, contract/, integration/, fixtures/
├── docs/                        # DATASET_CARD, LABEL_MAPPING_REPORT, ARCHITECTURE, MODEL_CARD, REQUIREMENTS_MATRIX
├── docker-compose.yml           # PostgreSQL 16 container
└── pyproject.toml
```

---

## Quickstart

### Option A — Full-Stack Docker (Any OS: Windows / macOS / Linux)

1. **Copy environment config** (optional — defaults work out of the box for local Docker):
   ```bash
   cp .env.example .env
   ```
2. **Build and start PostgreSQL 16 + FastAPI Backend + Nginx Frontend**:
   ```bash
   docker compose up -d --build
   ```
   - Frontend UI: `http://localhost:5173`
   - FastAPI Docs: `http://localhost:8000/docs`
   - Alembic database migrations run automatically on backend startup.
3. **On a fresh device without pre-generated `data/processed/` or `artifacts/`** (since raw data and weights are gitignored), place CADECv2 inside `data/data/data/` and run once inside the `backend` container:
   ```bash
   docker compose exec backend python -m scripts.prepare_data
   docker compose exec backend python -m scripts.train_baselines
   docker compose exec backend python -m scripts.train_transformer
   docker compose exec backend python -m scripts.evaluate_all
   ```

### Option B — Local Development (`.venv` + Docker PostgreSQL)

#### 1. Environment & PostgreSQL
```powershell
copy .env.example .env
docker compose up -d db
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
```

#### 2. Data Preparation, Training & Evaluation
```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_data
.\.venv\Scripts\python.exe -m scripts.train_baselines
.\.venv\Scripts\python.exe -m scripts.train_transformer
.\.venv\Scripts\python.exe -m scripts.evaluate_all
```

#### 3. Start Backend & Frontend
```powershell
# Terminal 1 — FastAPI API (http://127.0.0.1:8000)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — React + Vite Showcase UI (http://127.0.0.1:5173)
cd frontend
npm install
npm run dev
```

#### 4. Run Automated Verification
```powershell
.\.venv\Scripts\python.exe -m pytest -v
cd frontend; npm test; npm run build
```

---

## Documentation & Attribution

- [Dataset Card (CADECv2 Audit)](docs/DATASET_CARD.md)
- [Label Mapping & Gap Report](docs/LABEL_MAPPING_REPORT.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Model Card](docs/MODEL_CARD.md)
- [Requirements Traceability Matrix](docs/REQUIREMENTS_MATRIX.md)
- **Dataset Citation:** Xiang Dai (2024). *CADECv2: An annotated corpus of medical forum posts on patient-reported Adverse Drug Events (ADEs)*. CSIRO Data Access Portal. DOI: [`10.25919/3v5b-k950`](https://doi.org/10.25919/3v5b-k950) (CC BY 4.0).
