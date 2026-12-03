from __future__ import annotations

import pickle
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

from ml.data.schemas import NATIVE_TO_DOWNSTREAM, NormalizedDocument

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*|[^\w\s]")
_NATIVE_LABELS = ("Drug", "ADR", "Disease", "Symptom", "Finding")


def tokenize_with_offsets(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(0), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]


def _word_shape(tok: str) -> str:
    out = []
    for ch in tok:
        if ch.isupper():
            out.append("X")
        elif ch.islower():
            out.append("x")
        elif ch.isdigit():
            out.append("d")
        else:
            out.append(ch)
    return "".join(out[:8])


def _align_gold_bio(
    tokens: list[tuple[str, int, int]],
    doc: NormalizedDocument,
) -> list[str]:
    """Assign BIO tags from native CADECv2 entity segments (including discontinuous segments)."""
    tags = ["O"] * len(tokens)
    # Sort entities so longer spans win if overlapping
    sorted_ents = sorted(doc.entities, key=lambda e: -(e.end - e.start))
    for ent in sorted_ents:
        lbl = ent.native_label
        for seg in ent.segments:
            first = True
            for i, (_, t_s, t_e) in enumerate(tokens):
                # Overlap check
                if t_e <= seg.start or t_s >= seg.end:
                    continue
                if tags[i] != "O":
                    continue
                tags[i] = f"B-{lbl}" if first else f"I-{lbl}"
                first = False
    return tags


def _build_train_lexicon(train_docs: list[NormalizedDocument], min_freq: int = 2) -> dict[tuple[str, ...], str]:
    phrase_counts: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)
    for doc in train_docs:
        for ent in doc.entities:
            toks = tuple(t.lower() for t, _, _ in tokenize_with_offsets(ent.text))
            if 1 <= len(toks) <= 5:
                phrase_counts[toks][ent.native_label] += 1
    lexicon: dict[tuple[str, ...], str] = {}
    for toks, cnt in phrase_counts.items():
        top_lbl, freq = cnt.most_common(1)[0]
        if freq >= min_freq or (top_lbl == "Drug" and freq >= 1):
            lexicon[toks] = top_lbl
    return lexicon


def _lexicon_bio_tags(tokens: list[tuple[str, int, int]], lexicon: dict[tuple[str, ...], str]) -> list[str]:
    lower_toks = [t.lower() for t, _, _ in tokens]
    n = len(lower_toks)
    tags = ["O"] * n
    i = 0
    while i < n:
        matched = False
        for length in range(min(5, n - i), 0, -1):
            key = tuple(lower_toks[i : i + length])
            if key in lexicon:
                lbl = lexicon[key]
                tags[i] = f"B-{lbl}"
                for j in range(i + 1, i + length):
                    tags[j] = f"I-{lbl}"
                i += length
                matched = True
                break
        if not matched:
            i += 1
    return tags


def _token_features(
    tokens: list[tuple[str, int, int]],
    lex_tags: list[str],
    idx: int,
) -> dict[str, Any]:
    tok = tokens[idx][0]
    low = tok.lower()
    feats: dict[str, Any] = {
        "bias": 1.0,
        "w": low,
        "shape": _word_shape(tok),
        "is_upper": tok.isupper(),
        "is_title": tok.istitle(),
        "is_digit": tok.isdigit(),
        "pre2": low[:2],
        "pre3": low[:3],
        "suf2": low[-2:],
        "suf3": low[-3:],
        "suf4": low[-4:],
        "lex": lex_tags[idx],
    }
    for offset in (-2, -1, 1, 2):
        j = idx + offset
        pfx = f"n{offset}"
        if 0 <= j < len(tokens):
            ntok = tokens[j][0]
            feats[f"{pfx}_w"] = ntok.lower()
            feats[f"{pfx}_shape"] = _word_shape(ntok)
            feats[f"{pfx}_lex"] = lex_tags[j]
        else:
            feats[f"{pfx}_bound"] = True
    return feats


def decode_bio_to_spans(
    raw_text: str,
    tokens: list[tuple[str, int, int]],
    tags: list[str],
    scores: list[float],
    model_version: str,
    match_source: str = "supervised_ner",
) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    cur_label: str | None = None
    cur_start: int | None = None
    cur_end: int | None = None
    cur_scores: list[float] = []

    def _flush() -> None:
        if cur_label is not None and cur_start is not None and cur_end is not None:
            mean_score = sum(cur_scores) / max(len(cur_scores), 1)
            spans.append(
                {
                    "text": raw_text[cur_start:cur_end],
                    "native_label": cur_label,
                    "downstream_label": NATIVE_TO_DOWNSTREAM[cur_label],
                    "start": cur_start,
                    "end": cur_end,
                    "score": round(float(mean_score), 4),
                    "match_source": match_source,
                    "model_version": model_version,
                    "origin": "supervised_prediction",
                }
            )

    for (_, s, e), tag, sc in zip(tokens, tags, scores):
        if tag == "O" or "-" not in tag:
            _flush()
            cur_label = None
            continue
        prefix, lbl = tag.split("-", 1)
        if prefix == "B" or cur_label != lbl:
            _flush()
            cur_label = lbl
            cur_start = s
            cur_end = e
            cur_scores = [sc]
        else:
            cur_end = e
            cur_scores.append(sc)
    _flush()
    return spans


def evaluate_ner_strict_spans(
    docs: list[NormalizedDocument],
    predicted_spans_per_doc: list[list[dict[str, Any]]],
    use_downstream: bool = False,
    contiguous_only: bool = False,
) -> dict[str, Any]:
    """Compute strict-span P/R/F1 (exact start, exact end, exact label)."""
    tp: Counter[str] = Counter()
    fp: Counter[str] = Counter()
    fn: Counter[str] = Counter()
    discontinuous_gold_count = 0

    for doc, preds in zip(docs, predicted_spans_per_doc):
        gold_set: set[tuple[int, int, str]] = set()
        for ent in doc.entities:
            if ent.is_discontinuous:
                discontinuous_gold_count += 1
                if contiguous_only:
                    continue
            lbl = ent.downstream_label if use_downstream else ent.native_label
            gold_set.add((ent.start, ent.end, lbl))

        pred_set: set[tuple[int, int, str]] = {
            (p["start"], p["end"], p["downstream_label"] if use_downstream else p["native_label"])
            for p in preds
        }

        for item in pred_set:
            if item in gold_set:
                tp[item[2]] += 1
            else:
                fp[item[2]] += 1
        for item in gold_set:
            if item not in pred_set:
                fn[item[2]] += 1

    labels = sorted(set(tp.keys()) | set(fp.keys()) | set(fn.keys()))
    per_class: dict[str, dict[str, Any]] = {}
    f1s: list[float] = []
    for lbl in labels:
        c_tp, c_fp, c_fn = tp[lbl], fp[lbl], fn[lbl]
        p = c_tp / (c_tp + c_fp) if (c_tp + c_fp) > 0 else 0.0
        r = c_tp / (c_tp + c_fn) if (c_tp + c_fn) > 0 else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        f1s.append(f1)
        per_class[lbl] = {
            "support": c_tp + c_fn,
            "tp": c_tp,
            "fp": c_fp,
            "fn": c_fn,
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
        }

    tot_tp, tot_fp, tot_fn = sum(tp.values()), sum(fp.values()), sum(fn.values())
    micro_p = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
    micro_r = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 0.0
    micro_f1 = (2 * micro_p * micro_r / (micro_p + micro_r)) if (micro_p + micro_r) > 0 else 0.0
    macro_f1 = sum(f1s) / len(f1s) if f1s else 0.0

    return {
        "criterion": "strict_exact_span_and_label",
        "schema": "downstream_4class" if use_downstream else "native_cadecv2_5class",
        "contiguous_only": contiguous_only,
        "discontinuous_gold_count": discontinuous_gold_count,
        "doc_count": len(docs),
        "micro_precision": round(micro_p, 4),
        "micro_recall": round(micro_r, 4),
        "micro_f1": round(micro_f1, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class": per_class,
    }


@dataclass
class BaselineLexiconBioNER:
    vectorizer: DictVectorizer
    classifier: LogisticRegression
    lexicon: dict[tuple[str, ...], str]
    model_version: str = "ner-lexicon-bio-v1"

    def predict_entities(self, text: str) -> list[dict[str, Any]]:
        tokens = tokenize_with_offsets(text)
        if not tokens:
            return []
        lex_tags = _lexicon_bio_tags(tokens, self.lexicon)
        feats = [_token_features(tokens, lex_tags, i) for i in range(len(tokens))]
        X = self.vectorizer.transform(feats)
        probs = self.classifier.predict_proba(X)
        classes = self.classifier.classes_
        best_idx = probs.argmax(axis=1)
        tags = [str(classes[i]) for i in best_idx]
        scores = [float(probs[r, i]) for r, i in enumerate(best_idx)]
        return decode_bio_to_spans(
            text,
            tokens,
            tags,
            scores,
            model_version=self.model_version,
            match_source="lexicon_plus_bio_logreg",
        )


def train_and_evaluate_baseline_ner(
    train_docs: list[NormalizedDocument],
    test_docs: list[NormalizedDocument],
    artifacts_dir: Path,
) -> tuple[BaselineLexiconBioNER, dict[str, Any]]:
    lexicon = _build_train_lexicon(train_docs, min_freq=2)

    X_feats: list[dict[str, Any]] = []
    y_tags: list[str] = []
    for doc in train_docs:
        tokens = tokenize_with_offsets(doc.raw_text)
        if not tokens:
            continue
        lex_tags = _lexicon_bio_tags(tokens, lexicon)
        gold_tags = _align_gold_bio(tokens, doc)
        for i in range(len(tokens)):
            X_feats.append(_token_features(tokens, lex_tags, i))
            y_tags.append(gold_tags[i])

    vec = DictVectorizer(sparse=True)
    X_train = vec.fit_transform(X_feats)
    clf = LogisticRegression(max_iter=400, C=2.0, random_state=42)
    clf.fit(X_train, y_tags)

    model = BaselineLexiconBioNER(vectorizer=vec, classifier=clf, lexicon=lexicon)
    models_dir = artifacts_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    with (models_dir / "ner_baseline_bio.pkl").open("wb") as f:
        pickle.dump(model, f)

    test_preds = [model.predict_entities(d.raw_text) for d in test_docs]
    metrics = {
        "model_version": model.model_version,
        "origin": "supervised_prediction",
        "train_docs": len(train_docs),
        "test_docs": len(test_docs),
        "native_5class_all": evaluate_ner_strict_spans(test_docs, test_preds, use_downstream=False, contiguous_only=False),
        "native_5class_contiguous_only": evaluate_ner_strict_spans(test_docs, test_preds, use_downstream=False, contiguous_only=True),
        "downstream_4class_all": evaluate_ner_strict_spans(test_docs, test_preds, use_downstream=True, contiguous_only=False),
    }
    return model, metrics


def load_baseline_ner(artifacts_dir: Path) -> BaselineLexiconBioNER:
    with (artifacts_dir / "models" / "ner_baseline_bio.pkl").open("rb") as f:
        return pickle.load(f)
