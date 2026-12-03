# Label Mapping & Gap Report — CADECv2 to MediSense AI Ontology

## 1. Entity Schema Mapping
MediSense AI preserves native CADECv2 labels (`source_label`) alongside an optional unified downstream schema (`downstream_label`):

| CADECv2 Native Label | Downstream Schema | Role Supervision Usage | Notes |
|---|---|---|---|
| `Drug` | `DRUG` | Drug entity span | Explicit medication mention with character offsets |
| `ADR` | `ADE` | Adverse drug reaction span | Patient-reported undesirable event associated with medicine use |
| `Disease` | `DISORDER_SYMPTOM` | Indication / non-ADE condition | Used with `Symptom` for indication-role supervision (`indication_present`) |
| `Symptom` | `DISORDER_SYMPTOM` | Indication / non-ADE symptom | Used with `Disease` for indication-role supervision |
| `Finding` | `FINDING_UNRESOLVED` | Excluded / separate class | Never automatically treated as confirmed ADE or indication |

## 2. Document / Sentence Multi-Label Classification Targets
Because a single post frequently reports both an indication (why the drug was taken) and an adverse event, MediSense AI uses **independent binary targets** rather than mutually exclusive classes:
- `ade_present = 1` if document/sentence contains at least one `ADR` annotation (`3,306 / 3,530` documents).
- `indication_present = 1` if document/sentence contains at least one `Disease` or `Symptom` annotation (`1,588 / 3,530` documents). Both can be `1` simultaneously.
- `Finding` spans are tracked separately and do not force either `ade_present` or `indication_present`.

## 3. Documented Label Gaps (Zero Fabrication Policy)
CADECv2 contains **0** annotations for:
1. **Pairwise Relations (`TREATMENT_FOR`, `PATIENT_REPORTED_ASSOCIATION`, `NO_RELATION`, `UNCERTAIN`)**
2. **Assertion Qualifiers (`PRESENT`, `NEGATED`, `HYPOTHETICAL`, `HISTORICAL`, `PRE_EXISTING`, `UNCERTAIN`)**
3. **Temporal Relations (`BEFORE_MEDICATION`, `AFTER_MEDICATION`, `DURING_MEDICATION`, `UNCLEAR`)**
4. **Reported Outcomes (`IMPROVED`, `WORSENED`, `UNCHANGED`, `MEDICATION_STOPPED`, `UNKNOWN`)**
5. **Entity Types (`FUNCTION`, `TIME`, `OUTCOME`)**

### Mandatory Mitigation
- **No synthetic R/A/M files** are written into CADECv2.
- Pairwise relations, assertions, temporal relations, and outcomes are produced by a **deterministic ConText + linguistic-feature hybrid engine**, tagged explicitly as `rule_based_inference`.
- Missing annotations never imply `NO_RELATION`.
- Evaluation is strictly separated into:
  1. `CADECv2_EntityRole_Proxy` (evaluates agreement with native `ADR` vs `Disease/Symptom` role tags; never reported as true pairwise relation gold accuracy)
  2. `synthetic_eval_v1` (curated deterministic vignette suite)
  3. `medisense_reviewed_v1` (blind human-annotated & adjudicated subset via the MediSense Annotation/Review Studio, excluding `test.id` from any training/tuning).
