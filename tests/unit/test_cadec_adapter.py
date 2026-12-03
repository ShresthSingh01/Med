from __future__ import annotations

import json
from pathlib import Path

from ml.data.cadec_adapter import parse_brat_annotations, parse_topic_metadata
from ml.data.preprocessing import segment_sentences


def test_sentence_segmentation_preserves_offsets() -> None:
    text = "I take Dr. Smith's Drug X (2.5 mg.) for migraines.\nDrug Y gives me dizziness! Why?"
    sents = segment_sentences(text)
    assert len(sents) == 3
    for s in sents:
        assert text[s.start : s.end] == s.text
    assert sents[0].text == "I take Dr. Smith's Drug X (2.5 mg.) for migraines."
    assert sents[1].text == "Drug Y gives me dizziness!"
    assert sents[2].text == "Why?"


def test_discontinuous_and_unsorted_brat_spans() -> None:
    text = "I had severe patellar tendonitis in both knees yesterday."
    # Unsorted discontinuous spans: "knees" (41..46) + "patellar tendonitis in" (13..35)
    ann = "T1\tADR 41 46;13 35\tknees patellar tendonitis in\n"
    entities, notes, warnings, stats = parse_brat_annotations("TEST.1", text, ann)
    assert len(entities) == 1
    e = entities[0]
    assert e.native_label == "ADR"
    assert e.downstream_label == "ADE"
    assert e.is_discontinuous is True
    assert stats["discontinuous"] == 1
    assert [(seg.start, seg.end) for seg in e.segments] == [(13, 35), (41, 46)]
    assert e.offset_valid is True


def test_crlf_offset_reconciliation() -> None:
    raw_text = "First line.\r\nSecond line has dizziness here."
    # Offset 28..37 corresponds to LF-normalized text ("First line.\nSecond line has dizziness")
    ann = "T1\tADR 28 37\tdizziness\n"
    entities, _, _, stats = parse_brat_annotations("TEST.2", raw_text, ann)
    assert len(entities) == 1
    e = entities[0]
    assert e.offset_valid is True
    assert e.offset_reconciled is True
    assert stats["reconciled_crlf"] == 1
    assert raw_text[e.start : e.end] == "dizziness"


def test_finding_never_mapped_to_ade_or_indication() -> None:
    text = "Lab test showed elevated liver enzymes."
    ann = "T1\tFinding 16 38\televated liver enzymes\n"
    entities, _, _, _ = parse_brat_annotations("TEST.3", text, ann)
    assert len(entities) == 1
    assert entities[0].native_label == "Finding"
    assert entities[0].downstream_label == "FINDING_UNRESOLVED"


def test_topic_metadata_parsing() -> None:
    assert parse_topic_metadata("CYMBALTA-CYMBALTA.458") == ("CYMBALTA", "CYMBALTA")
    assert parse_topic_metadata("ANTIHYPERTENSIVES-COZAAR.15") == ("ANTIHYPERTENSIVES", "COZAAR")
    assert parse_topic_metadata("DICLOFENAC-VOLTAREN-XR.3") == ("DICLOFENAC", "VOLTAREN-XR")
