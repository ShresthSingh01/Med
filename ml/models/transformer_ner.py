from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForTokenClassification, AutoTokenizer

from ml.data.schemas import NATIVE_TO_DOWNSTREAM, NormalizedDocument
from ml.models.ner import evaluate_ner_strict_spans

BASE_MODEL_NAME = "google/electra-small-discriminator"
BIO_LABELS = [
    "O",
    "B-Drug",
    "I-Drug",
    "B-ADR",
    "I-ADR",
    "B-Disease",
    "I-Disease",
    "B-Symptom",
    "I-Symptom",
    "B-Finding",
    "I-Finding",
]
LABEL2ID = {lbl: idx for idx, lbl in enumerate(BIO_LABELS)}
ID2LABEL = {idx: lbl for idx, lbl in enumerate(BIO_LABELS)}


def _set_seed(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _encode_sentence_examples(
    docs: list[NormalizedDocument],
    tokenizer: Any,
    max_length: int = 128,
) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    for doc in docs:
        for sent in doc.sentences:
            if not sent.text.strip():
                continue
            enc = tokenizer(
                sent.text,
                return_offsets_mapping=True,
                truncation=True,
                max_length=max_length,
            )
            offsets = enc["offset_mapping"]
            labels = [-100] * len(offsets)
            for idx, (s, e) in enumerate(offsets):
                if s == 0 and e == 0:
                    continue
                labels[idx] = LABEL2ID["O"]

            # Align CADECv2 entity segments overlapping this sentence
            for ent in sorted(doc.entities, key=lambda x: -(x.end - x.start)):
                for seg in ent.segments:
                    if seg.end <= sent.start or seg.start >= sent.end:
                        continue
                    rel_s = seg.start - sent.start
                    rel_e = seg.end - sent.start
                    first = True
                    for idx, (tok_s, tok_e) in enumerate(offsets):
                        if tok_s == 0 and tok_e == 0:
                            continue
                        if tok_e <= rel_s or tok_s >= rel_e:
                            continue
                        if labels[idx] != LABEL2ID["O"]:
                            continue
                        tag = f"B-{ent.native_label}" if first else f"I-{ent.native_label}"
                        labels[idx] = LABEL2ID[tag]
                        first = False

            examples.append(
                {
                    "input_ids": enc["input_ids"],
                    "attention_mask": enc["attention_mask"],
                    "labels": labels,
                }
            )
    return examples


class _TokenDataset(Dataset):
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> dict[str, Any]:
        return self.items[idx]


def _collate_fn(batch: list[dict[str, Any]], pad_token_id: int) -> dict[str, torch.Tensor]:
    max_len = max(len(x["input_ids"]) for x in batch)
    input_ids, attn_masks, labels = [], [], []
    for x in batch:
        pad = max_len - len(x["input_ids"])
        input_ids.append(x["input_ids"] + [pad_token_id] * pad)
        attn_masks.append(x["attention_mask"] + [0] * pad)
        labels.append(x["labels"] + [-100] * pad)
    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "attention_mask": torch.tensor(attn_masks, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
    }


class TransformerNER:
    """CPU-friendly compact transformer token classifier (google/electra-small-discriminator)."""

    def __init__(self, model_dir: Path, model_version: str = "ner-electra-small-v1") -> None:
        self.model_dir = model_dir
        self.model_version = model_version
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
        self.model = AutoModelForTokenClassification.from_pretrained(str(model_dir))
        self.model.eval()

    def predict_entities(self, raw_text: str, sentences: list[tuple[int, int, str]]) -> list[dict[str, Any]]:
        return _predict_sentences_with_model(
            self.model,
            self.tokenizer,
            raw_text,
            sentences,
            model_version=self.model_version,
        )


@torch.inference_mode()
def _predict_sentences_with_model(
    model: AutoModelForTokenClassification,
    tokenizer: Any,
    raw_text: str,
    sentences: list[tuple[int, int, str]],
    model_version: str = "ner-electra-small-v1",
) -> list[dict[str, Any]]:
    entities: list[dict[str, Any]] = []
    for s_start, _s_end, s_text in sentences:
        if not s_text.strip():
            continue
        # ponytail: max_length=128 per sentence ceiling; upgrade path is stride=32 chunking.
        enc = tokenizer(
            s_text,
            return_offsets_mapping=True,
            truncation=True,
            max_length=128,
            return_tensors="pt",
        )
        offsets = enc.pop("offset_mapping")[0].tolist()
        logits = model(**enc).logits[0]
        probs = torch.softmax(logits, dim=-1)
        pred_ids = probs.argmax(dim=-1).tolist()
        pred_scores = probs.max(dim=-1).values.tolist()

        cur_lbl: str | None = None
        cur_s: int | None = None
        cur_e: int | None = None
        cur_sc: list[float] = []
        prev_tok_e: int | None = None

        def _flush() -> None:
            if cur_lbl is not None and cur_s is not None and cur_e is not None:
                abs_s, abs_e = s_start + cur_s, s_start + cur_e
                entities.append(
                    {
                        "text": raw_text[abs_s:abs_e],
                        "native_label": cur_lbl,
                        "downstream_label": NATIVE_TO_DOWNSTREAM[cur_lbl],
                        "start": abs_s,
                        "end": abs_e,
                        "score": round(float(sum(cur_sc) / max(len(cur_sc), 1)), 4),
                        "match_source": "electra_small_token_clf",
                        "model_version": model_version,
                        "origin": "supervised_prediction",
                    }
                )

        for (tok_s, tok_e), pid, sc in zip(offsets, pred_ids, pred_scores):
            if tok_s == 0 and tok_e == 0:
                continue
            # Keep subwords of the same alphanumeric word glued to the active word label
            is_same_word_subword = (
                prev_tok_e is not None
                and tok_s == prev_tok_e
                and s_text[tok_s:tok_e].isalnum()
                and tok_s > 0
                and s_text[tok_s - 1].isalnum()
            )
            prev_tok_e = tok_e
            if is_same_word_subword:
                if cur_lbl is not None:
                    cur_e = tok_e
                    cur_sc.append(sc)
                continue

            tag = ID2LABEL[pid]
            if tag == "O":
                _flush()
                cur_lbl = None
                continue
            pfx, lbl = tag.split("-", 1)
            if pfx == "B" or cur_lbl != lbl:
                _flush()
                cur_lbl = lbl
                cur_s = tok_s
                cur_e = tok_e
                cur_sc = [sc]
            else:
                cur_e = tok_e
                cur_sc.append(sc)
        _flush()
    return entities


def train_and_evaluate_transformer_ner(
    train_docs: list[NormalizedDocument],
    dev_docs: list[NormalizedDocument],
    test_docs: list[NormalizedDocument],
    artifacts_dir: Path,
    epochs: int = 3,
    batch_size: int = 32,
    lr: float = 5e-5,
) -> tuple[TransformerNER, dict[str, Any]]:
    _set_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL_NAME)
    model = AutoModelForTokenClassification.from_pretrained(
        BASE_MODEL_NAME,
        num_labels=len(BIO_LABELS),
        id2label=ID2LABEL,
        label2id=LABEL2ID,
    )

    train_items = _encode_sentence_examples(train_docs, tokenizer, max_length=128)
    train_loader = DataLoader(
        _TokenDataset(train_items),
        batch_size=batch_size,
        shuffle=True,
        collate_fn=lambda b: _collate_fn(b, tokenizer.pad_token_id or 0),
    )

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    save_dir = artifacts_dir / "models" / "ner-electra-small-v1"
    save_dir.mkdir(parents=True, exist_ok=True)

    best_dev_f1 = -1.0
    history: list[dict[str, Any]] = []

    for epoch in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        for batch in train_loader:
            optimizer.zero_grad()
            out = model(**batch)
            out.loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            total_loss += float(out.loss.item())

        avg_loss = total_loss / max(len(train_loader), 1)
        # Evaluate on dev_docs
        model.eval()
        tokenizer.save_pretrained(str(save_dir))
        # Temporarily evaluate via wrapper logic in memory
        dev_preds = _predict_docs_with_model(model, tokenizer, dev_docs)
        dev_eval = evaluate_ner_strict_spans(dev_docs, dev_preds, use_downstream=False, contiguous_only=False)
        dev_f1 = dev_eval["micro_f1"]
        history.append({"epoch": epoch, "train_loss": round(avg_loss, 4), "dev_micro_f1": dev_f1})
        print(f"[ner-electra-small-v1] Epoch {epoch}/{epochs} loss={avg_loss:.4f} dev_micro_f1={dev_f1:.4f}")

        if dev_f1 >= best_dev_f1:
            best_dev_f1 = dev_f1
            model.save_pretrained(str(save_dir))
            tokenizer.save_pretrained(str(save_dir))

    best_ner = TransformerNER(save_dir)
    test_preds = [
        best_ner.predict_entities(d.raw_text, [(s.start, s.end, s.text) for s in d.sentences])
        for d in test_docs
    ]
    metrics = {
        "model_version": best_ner.model_version,
        "base_model": BASE_MODEL_NAME,
        "origin": "supervised_prediction",
        "epochs": epochs,
        "train_docs": len(train_docs),
        "dev_docs": len(dev_docs),
        "test_docs": len(test_docs),
        "training_history": history,
        "native_5class_all": evaluate_ner_strict_spans(test_docs, test_preds, use_downstream=False, contiguous_only=False),
        "native_5class_contiguous_only": evaluate_ner_strict_spans(test_docs, test_preds, use_downstream=False, contiguous_only=True),
        "downstream_4class_all": evaluate_ner_strict_spans(test_docs, test_preds, use_downstream=True, contiguous_only=False),
    }
    (save_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return best_ner, metrics


def _predict_docs_with_model(
    model: AutoModelForTokenClassification,
    tokenizer: Any,
    docs: list[NormalizedDocument],
) -> list[list[dict[str, Any]]]:
    return [
        _predict_sentences_with_model(
            model,
            tokenizer,
            d.raw_text,
            [(s.start, s.end, s.text) for s in d.sentences],
        )
        for d in docs
    ]
