# Dataset Card — CADECv2 (MediSense AI Audit)

## 1. Provenance & Licence
- **Dataset name**: CADECv2 (`CSIRO` Data Access Portal collection `000062387v004`)
- **Creator**: Xiang Dai (CSIRO)
- **Identifier / DOI**: `https://doi.org/10.25919/3v5b-k950`
- **Licence**: Creative Commons Attribution 4.0 International (CC BY 4.0) — see [Creative Commons Attribution.html](file:///d:/SIG_Project/data/metadata/Creative%20Commons%20Attribution.html)
- **Archive checksum**: `68a09a83df524da9acb82bd2eb4c2da82301f2997736e9c2fd885e5c28cb89b1` (`.data/data.zip`)
- **Local storage rule**: Raw files in `data/data/data/` remain strictly read-only and excluded from Git.

## 2. Corpus Inventory & Reconciliation
Empirical audit of `d:\SIG_Project\data\data\data`:

| Metric | Count | Notes |
|---|---:|---|
| `.ann` annotation files | 3,548 | Across 25 AskAPatient drug-board prefixes |
| `.txt` post files | 3,530 | Matched `.txt` + `.ann` documents |
| Orphan `.ann` files (missing `.txt`) | 18 | Quarantined in `data/processed/audit_report.json` (`13` in `train.id`, `4` in `dev.id`, `1` in `test.id`) |
| Empty `.ann` files | 74 | Posts with zero entity spans (valid negative documents) |
| Total `T` entity annotations (across 3,548 `.ann`) | 32,613 | Raw BRAT span records (`32,441` in the `3,530` matched documents) |
| Discontinuous `;`-separated spans | 2,632 | `2,624` in matched docs (~8.1% of spans); some have non-ascending segment order (e.g. `104 109;76 98`) |
| CRLF/LF reconciled offsets | 246 | Reconciled back to immutable `raw_text` character indices; `2` unrecoverable embedded-`\n` BRAT surface quirks |
| `#` `AnnotatorNotes` lines | 66 | Preserved as metadata notes |
| BRAT `R` (Relation) lines | **0** | **Not present in CADECv2** |
| BRAT `A` / `M` (Assertion/Attribute) lines | **0** | **Not present in CADECv2** |

### Drug-Board Prefixes (Matched 3,530 `.txt` Posts)
- `CYMBALTA` (`CYMBALTA-CYMBALTA`: 1,802)
- `NEXIUM` (`NEXIUM-NEXIUM`: 688)
- `PPIS` (`ZANTAC150`: 185, `DEXILANT`: 94, `PEPCID`: 83, `PEPCIDAC`: 32, `ZANTAC75`: 20, `AXID`: 6, `PEPCIDRPD`: 1)
- `ANTIHYPERTENSIVES` (`NORVASC`: 178, `DIOVAN`: 130, `COZAAR`: 67, `DIOVANHCT`: 37, `VALSARTAN`: 2)
- `DICLOFENAC` (`ARTHROTEC`: 116, `VOLTAREN`: 40, `VOLTAREN-XR`: 16, `CATAFLAM`: 9, `DICLOFENACSODIUM`: 6, `CAMBIA`: 4, `PENNSAID`: 4, `ZIPSOR`: 4, `SOLARAZE`: 3, `DICLOFENACPOTASSIUM`: 2, `FLECTOR`: 1)

## 3. Native Entity Distribution (All 3,548 `.ann` Files)
| Native Label | Count | Semantic Role in CADECv2 |
|---|---:|---|
| `ADR` | 23,538 | Patient-reported adverse drug reaction |
| `Drug` | 4,995 | Mentioned medication / brand / active ingredient |
| `Symptom` | 2,142 | Symptom (indication, pre-existing, or non-ADR complaint) |
| `Disease` | 1,577 | Disease / condition / indication |
| `Finding` | 361 | Clinical finding / miscellaneous observation |

## 4. Data Integrity & Parsing Anomalies Observed
1. **Mixed line-ending offsets**: 69 of 250 raw offset mismatches resolve when `\r\n` is normalized to `\n`. However, 39 files still exhibit mixed CRLF/LF offsets *within the same `.ann` file* (e.g., `CYMBALTA-CYMBALTA.1064`) or off-by-1 source typos (e.g., `CYMBALTA-CYMBALTA.1147` `"Dry mout"`).
2. **Wrapped multi-line text in `.ann`**: 3 files (`CYMBALTA-CYMBALTA.458`, `CYMBALTA-CYMBALTA.2261`, `PPIS-PEPCID.93`) contain unescaped newlines inside annotation text fields.
3. **Implicit forum-board drug**: Only **54.0% (1,907 / 3,530)** of matched posts mention an explicit in-text `Drug` span, whereas **93.7% (3,306 / 3,530)** contain `ADR` spans. Topic drug names are parsed from the filename prefix (`implicit_topic_drug`) as metadata only and are never fabricated as character offsets.

## 5. Split Provenance & Leakage Controls
- Supplied ID lists exist in `data/data/data/split/{train.id, dev.id, test.id}` (`2,485 / 354 / 709`, zero ID overlap).
- After quarantining the 18 orphan `.ann` files without `.txt`, matched document splits are:
  - **Train**: 2,472 documents
  - **Dev**: 350 documents
  - **Test**: 708 documents (frozen; never used for vocabulary building, threshold tuning, or feature fitting)
- Note: Author IDs are not present in the CADECv2 `.txt`/`.ann` archive, so document-level splitting is enforced strictly by document ID.
