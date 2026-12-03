from __future__ import annotations

import json
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

from ml.data.schemas import NormalizedDocument


def _tune_threshold(y_true: np.ndarray, probs: np.ndarray) -> float:
    best_t = 0.5
    best_f1 = -1.0
    for t in np.linspace(0.2, 0.85, 27):
        preds = (probs >= t).astype(int)
        score = f1_score(y_true, preds, zero_division=0)
        if score > best_f1:
            best_f1 = score
            best_t = float(round(t, 4))
    return best_t


def _binary_metrics(y_true: np.ndarray, probs: np.ndarray, threshold: float) -> dict[str, Any]:
    preds = (probs >= threshold).astype(int)
    cm = confusion_matrix(y_true, preds, labels=[0, 1]).tolist()
    return {
        "support_positive": int(y_true.sum()),
        "support_negative": int((1 - y_true).sum()),
        "threshold": threshold,
        "precision": round(float(precision_score(y_true, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, preds, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_true, probs)), 4) if y_true.sum() > 0 else 0.0,
        "roc_auc": round(float(roc_auc_score(y_true, probs)), 4) if 0 < y_true.sum() < len(y_true) else 0.0,
        "confusion_matrix": {"labels": [0, 1], "matrix": cm},
    }


def _make_doc_vectorizer() -> FeatureUnion:
    return FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=25000, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=25000, sublinear_tf=True)),
        ]
    )


def _extract_span_context(text: str, start: int, end: int, window_chars: int = 80) -> str:
    left = text[max(0, start - window_chars) : start].strip()
    span = text[start:end].strip()
    right = text[end : min(len(text), end + window_chars)].strip()
    return f"LEFT: {left} || SPAN: {span} || RIGHT: {right}"


@dataclass
class MultiLabelDocArtifacts:
    vectorizer: FeatureUnion
    ade_logreg: LogisticRegression
    ind_logreg: LogisticRegression
    ade_svc: CalibratedClassifierCV
    ind_svc: CalibratedClassifierCV
    thresholds: dict[str, dict[str, float]]
    span_role_vectorizer: TfidfVectorizer
    span_role_clf: LogisticRegression
    model_version: str = "doc-multilabel-tfidf-v1"

    def predict_document(self, text: str) -> dict[str, Any]:
        x = self.vectorizer.transform([text])
        ade_prob = float(self.ade_logreg.predict_proba(x)[0, 1])
        ind_prob = float(self.ind_logreg.predict_proba(x)[0, 1])
        ade_t = self.thresholds["logreg"]["ade_present"]
        ind_t = self.thresholds["logreg"]["indication_present"]
        return {
            "ade_present": ade_prob >= ade_t,
            "ade_score": round(ade_prob, 4),
            "ade_threshold": ade_t,
            "indication_present": ind_prob >= ind_t,
            "indication_score": round(ind_prob, 4),
            "indication_threshold": ind_t,
            "model_version": self.model_version,
            "origin": "supervised_prediction",
        }

    def predict_span_is_ade(self, text: str, start: int, end: int) -> float:
        ctx = _extract_span_context(text, start, end)
        x = self.span_role_vectorizer.transform([ctx])
        return float(self.span_role_clf.predict_proba(x)[0, 1])


def train_and_evaluate_doc_classifiers(
    train_docs: list[NormalizedDocument],
    dev_docs: list[NormalizedDocument],
    test_docs: list[NormalizedDocument],
    artifacts_dir: Path,
) -> tuple[MultiLabelDocArtifacts, dict[str, Any]]:
    """Train independent ade_present & indication_present classifiers + span-role disambiguator."""
    x_train_text = [d.raw_text for d in train_docs]
    x_dev_text = [d.raw_text for d in dev_docs]
    x_test_text = [d.raw_text for d in test_docs]

    y_train_ade = np.array([int(d.ade_present) for d in train_docs])
    y_dev_ade = np.array([int(d.ade_present) for d in dev_docs])
    y_test_ade = np.array([int(d.ade_present) for d in test_docs])

    y_train_ind = np.array([int(d.indication_present) for d in train_docs])
    y_dev_ind = np.array([int(d.indication_present) for d in dev_docs])
    y_test_ind = np.array([int(d.indication_present) for d in test_docs])

    # Fit vectorizer strictly on train_docs
    vec = _make_doc_vectorizer()
    X_train = vec.fit_transform(x_train_text)
    X_dev = vec.transform(x_dev_text)
    X_test = vec.transform(x_test_text)

    ade_logreg = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    ade_logreg.fit(X_train, y_train_ade)
    ind_logreg = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    ind_logreg.fit(X_train, y_train_ind)

    ade_svc = CalibratedClassifierCV(LinearSVC(class_weight="balanced", random_state=42), cv=3)
    ade_svc.fit(X_train, y_train_ade)
    ind_svc = CalibratedClassifierCV(LinearSVC(class_weight="balanced", random_state=42), cv=3)
    ind_svc.fit(X_train, y_train_ind)

    # Tune thresholds strictly on dev_docs
    t_logreg_ade = _tune_threshold(y_dev_ade, ade_logreg.predict_proba(X_dev)[:, 1])
    t_logreg_ind = _tune_threshold(y_dev_ind, ind_logreg.predict_proba(X_dev)[:, 1])
    t_svc_ade = _tune_threshold(y_dev_ade, ade_svc.predict_proba(X_dev)[:, 1])
    t_svc_ind = _tune_threshold(y_dev_ind, ind_svc.predict_proba(X_dev)[:, 1])

    thresholds = {
        "logreg": {"ade_present": t_logreg_ade, "indication_present": t_logreg_ind},
        "linear_svc": {"ade_present": t_svc_ade, "indication_present": t_svc_ind},
    }

    # Span-level ADR vs Disease/Symptom context classifier (excluding Finding!)
    def _build_span_xy(docs: list[NormalizedDocument]) -> tuple[list[str], np.ndarray]:
        texts, ys = [], []
        for d in docs:
            for e in d.entities:
                if e.native_label == "ADR":
                    texts.append(_extract_span_context(d.raw_text, e.start, e.end))
                    ys.append(1)
                elif e.native_label in ("Disease", "Symptom"):
                    texts.append(_extract_span_context(d.raw_text, e.start, e.end))
                    ys.append(0)
        return texts, np.array(ys)

    s_train_x, s_train_y = _build_span_xy(train_docs)
    s_dev_x, s_dev_y = _build_span_xy(dev_docs)
    s_test_x, s_test_y = _build_span_xy(test_docs)

    span_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=30000, sublinear_tf=True)
    S_train = span_vec.fit_transform(s_train_x)
    S_dev = span_vec.transform(s_dev_x)
    S_test = span_vec.transform(s_test_x)

    span_clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    span_clf.fit(S_train, s_train_y)
    t_span = _tune_threshold(s_dev_y, span_clf.predict_proba(S_dev)[:, 1])

    bundle = MultiLabelDocArtifacts(
        vectorizer=vec,
        ade_logreg=ade_logreg,
        ind_logreg=ind_logreg,
        ade_svc=ade_svc,
        ind_svc=ind_svc,
        thresholds=thresholds,
        span_role_vectorizer=span_vec,
        span_role_clf=span_clf,
    )

    models_dir = artifacts_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    with (models_dir / "doc_multilabel_bundle.pkl").open("wb") as f:
        pickle.dump(bundle, f)

    metrics = {
        "origin": "supervised_prediction",
        "dataset_split": "CADECv2_test_708",
        "doc_count_train": len(train_docs),
        "doc_count_dev": len(dev_docs),
        "doc_count_test": len(test_docs),
        "note": "Independent binary labels (ade_present from ADR; indication_present from Disease/Symptom; Finding excluded). Both labels may be positive.",
        "models": {
            "doc-multilabel-tfidf-logreg-v1": {
                "ade_present": _binary_metrics(y_test_ade, ade_logreg.predict_proba(X_test)[:, 1], t_logreg_ade),
                "indication_present": _binary_metrics(y_test_ind, ind_logreg.predict_proba(X_test)[:, 1], t_logreg_ind),
            },
            "doc-multilabel-tfidf-svc-v1": {
                "ade_present": _binary_metrics(y_test_ade, ade_svc.predict_proba(X_test)[:, 1], t_svc_ade),
                "indication_present": _binary_metrics(y_test_ind, ind_svc.predict_proba(X_test)[:, 1], t_svc_ind),
            },
            "span-role-logreg-v1": {
                "task": "ADR (1) vs Disease/Symptom (0) context classification (Finding excluded)",
                **_binary_metrics(s_test_y, span_clf.predict_proba(S_test)[:, 1], t_span),
            },
        },
    }
    return bundle, metrics


def load_doc_bundle(artifacts_dir: Path) -> MultiLabelDocArtifacts:
    with (artifacts_dir / "models" / "doc_multilabel_bundle.pkl").open("rb") as f:
        return pickle.load(f)
