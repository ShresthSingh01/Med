from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterable

from ml.data.schemas import (
    NATIVE_TO_DOWNSTREAM,
    AnnotatorNote,
    GoldEntity,
    NativeCadecLabel,
    SpanSegment,
)

_BRAT_RECORD_RE = re.compile(r"^(T\d+|R\d+|A\d+|M\d+|#\d+)\t")
_NOTE_RE = re.compile(r"^AnnotatorNotes\s+(T\d+)$")


def build_lf_to_raw_map(raw_text: str) -> list[int]:
    """Map character index in LF-normalized text ('\\r\\n' -> '\\n') back to raw_text index."""
    mapping: list[int] = []
    i = 0
    n = len(raw_text)
    while i < n:
        if raw_text[i] == "\r" and i + 1 < n and raw_text[i + 1] == "\n":
            mapping.append(i + 1)
            i += 2
        else:
            mapping.append(i)
            i += 1
    mapping.append(n)  # end-exclusive sentinel
    return mapping


def parse_topic_metadata(doc_id: str) -> tuple[str, str]:
    """Extract forum board category and topic drug name from CADECv2 stem."""
    prefix = doc_id.rsplit(".", 1)[0]
    if "-" in prefix:
        board, topic_drug = prefix.split("-", 1)
    else:
        board, topic_drug = prefix, prefix
    return board, topic_drug


def _slice_segments(text: str, segments: Iterable[SpanSegment]) -> str:
    return " ".join(text[s.start : s.end] for s in segments)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\r\n", "\n")).strip()


def _parse_brat_lines(ann_text: str) -> tuple[list[str], list[str]]:
    """Split BRAT .ann content into logical lines, capturing stray wrapped text as warnings."""
    records: list[str] = []
    warnings: list[str] = []
    for raw_line in ann_text.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line.strip():
            continue
        if _BRAT_RECORD_RE.match(line):
            records.append(line)
        else:
            warnings.append(f"non_brat_continuation_line: {line[:80]}")
    return records, warnings


def parse_brat_annotations(
    doc_id: str,
    raw_text: str,
    ann_text: str,
) -> tuple[list[GoldEntity], list[AnnotatorNote], list[str], dict[str, int]]:
    """Parse BRAT .ann entities and notes with exact offset validation & CRLF reconciliation."""
    records, warnings = _parse_brat_lines(ann_text)
    lf_text = raw_text.replace("\r\n", "\n")
    lf_to_raw = build_lf_to_raw_map(raw_text)

    entities: list[GoldEntity] = []
    notes: list[AnnotatorNote] = []
    stats = {
        "discontinuous": 0,
        "reconciled_crlf": 0,
        "unreconciled_offset": 0,
        "unexpected_records": 0,
    }

    for rec in records:
        if rec.startswith("#"):
            parts = rec.split("\t", 2)
            if len(parts) == 3:
                m = _NOTE_RE.match(parts[1].strip())
                if m:
                    notes.append(
                        AnnotatorNote(
                            note_id=parts[0],
                            target_entity_id=m.group(1),
                            note=parts[2].strip(),
                        )
                    )
            continue

        if not rec.startswith("T"):
            stats["unexpected_records"] += 1
            warnings.append(f"unexpected_brat_record: {rec[:80]}")
            continue

        parts = rec.split("\t", 2)
        if len(parts) < 3:
            stats["unexpected_records"] += 1
            warnings.append(f"malformed_t_record: {rec[:80]}")
            continue

        ent_id, meta, ann_surface = parts[0], parts[1], parts[2]
        if " " not in meta:
            stats["unexpected_records"] += 1
            warnings.append(f"malformed_meta: {rec[:80]}")
            continue

        raw_label, spans_spec = meta.split(" ", 1)
        if raw_label not in NATIVE_TO_DOWNSTREAM:
            stats["unexpected_records"] += 1
            warnings.append(f"unknown_entity_label: {raw_label}")
            continue

        native_label: NativeCadecLabel = raw_label  # type: ignore[assignment]
        downstream_label = NATIVE_TO_DOWNSTREAM[native_label]

        raw_segments: list[SpanSegment] = []
        parse_ok = True
        for chunk in spans_spec.split(";"):
            bounds = chunk.strip().split()
            if len(bounds) != 2:
                parse_ok = False
                break
            try:
                s_idx, e_idx = int(bounds[0]), int(bounds[1])
            except ValueError:
                parse_ok = False
                break
            if s_idx < 0 or e_idx <= s_idx:
                parse_ok = False
                break
            raw_segments.append(SpanSegment(start=s_idx, end=e_idx))

        if not parse_ok or not raw_segments:
            stats["unexpected_records"] += 1
            warnings.append(f"invalid_span_bounds:{ent_id}:{spans_spec}")
            continue

        is_discontinuous = len(raw_segments) > 1
        if is_discontinuous:
            stats["discontinuous"] += 1

        # Preserve CADECv2 slice order first; check exact match against raw_text
        n_raw = len(raw_text)
        raw_in_bounds = all(seg.end <= n_raw for seg in raw_segments)
        reconciled = False
        offset_valid = True
        offset_warning: str | None = None
        final_segments = raw_segments

        if raw_in_bounds and _slice_segments(raw_text, raw_segments) == ann_surface:
            pass
        elif raw_in_bounds and _normalize_ws(_slice_segments(raw_text, raw_segments)) == _normalize_ws(ann_surface):
            # Exact indices match modulo newline/whitespace normalization
            pass
        else:
            # Try LF -> raw_text index mapping (for CRLF files annotated under LF offsets)
            n_lf = len(lf_text)
            if all(seg.end <= n_lf for seg in raw_segments):
                lf_slice = _slice_segments(lf_text, raw_segments)
                if lf_slice == ann_surface or _normalize_ws(lf_slice) == _normalize_ws(ann_surface):
                    final_segments = [
                        SpanSegment(start=lf_to_raw[seg.start], end=lf_to_raw[seg.end])
                        for seg in raw_segments
                    ]
                    reconciled = True
                    stats["reconciled_crlf"] += 1

            if not reconciled:
                # Try sorted segments in case discontinuous text was ordered ascending in surface
                sorted_segs = sorted(raw_segments, key=lambda s: (s.start, s.end))
                if raw_in_bounds and _normalize_ws(_slice_segments(raw_text, sorted_segs)) == _normalize_ws(ann_surface):
                    final_segments = sorted_segs
                elif all(seg.end <= n_lf for seg in sorted_segs) and _normalize_ws(
                    _slice_segments(lf_text, sorted_segs)
                ) == _normalize_ws(ann_surface):
                    final_segments = [
                        SpanSegment(start=lf_to_raw[seg.start], end=lf_to_raw[seg.end])
                        for seg in sorted_segs
                    ]
                    reconciled = True
                    stats["reconciled_crlf"] += 1
                else:
                    # Try small +-2 char boundary check in case of CRLF boundary shift
                    offset_valid = False
                    stats["unreconciled_offset"] += 1
                    extracted = _slice_segments(raw_text, raw_segments) if raw_in_bounds else "<out_of_bounds>"
                    offset_warning = f"{ent_id}: ann={ann_surface!r} != raw={extracted!r}"
                    warnings.append(f"offset_mismatch:{offset_warning}")
                    # Clamp to raw_text bounds only if out of bounds so indices remain valid slices
                    final_segments = [
                        SpanSegment(start=min(seg.start, max(n_raw - 1, 0)), end=min(seg.end, n_raw))
                        for seg in raw_segments
                        if min(seg.start, max(n_raw - 1, 0)) < min(seg.end, n_raw)
                    ]
                    if not final_segments:
                        continue

        # Sort segments chronologically for downstream contiguous/span rendering
        ordered_segments = sorted(final_segments, key=lambda s: (s.start, s.end))
        canonical_text = _slice_segments(raw_text, ordered_segments) if offset_valid else ann_surface

        entities.append(
            GoldEntity(
                entity_id=ent_id,
                native_label=native_label,
                downstream_label=downstream_label,
                text=canonical_text,
                segments=ordered_segments,
                start=ordered_segments[0].start,
                end=ordered_segments[-1].end,
                is_discontinuous=is_discontinuous,
                offset_reconciled=reconciled,
                offset_valid=offset_valid,
                offset_warning=offset_warning,
            )
        )

    return entities, notes, warnings, stats


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
