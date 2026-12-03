from __future__ import annotations

import re

from ml.data.schemas import SentenceSpan

# Common abbreviations that should not prematurely terminate a sentence.
_ABBREV_RE = re.compile(
    r"(?:Dr|Mr|Mrs|Ms|Prof|vs|etc|e\.g|i\.e|mg|mcg|ml|approx|no)\.$",
    re.IGNORECASE,
)


def segment_sentences(raw_text: str) -> list[SentenceSpan]:
    """Split raw_text into sentence spans while strictly preserving character offsets into raw_text."""
    if not raw_text:
        return []

    spans: list[SentenceSpan] = []
    n = len(raw_text)
    seg_start = 0

    def _emit(end_idx: int) -> None:
        nonlocal seg_start
        # Trim outer whitespace cleanly without modifying raw_text indices
        s = seg_start
        e = end_idx
        while s < e and raw_text[s].isspace():
            s += 1
        while e > s and raw_text[e - 1].isspace():
            e -= 1
        if e > s:
            spans.append(
                SentenceSpan(
                    ordinal=len(spans),
                    start=s,
                    end=e,
                    text=raw_text[s:e],
                )
            )
        seg_start = end_idx

    i = 0
    while i < n:
        ch = raw_text[i]
        if ch == "\n":
            # Newline ends the current line/paragraph sentence
            _emit(i)
            seg_start = i + 1
            i += 1
            continue

        if ch in ".!?":
            # Consume consecutive punctuation like "..." or "?!"
            j = i + 1
            while j < n and raw_text[j] in ".!?":
                j += 1
            # Check abbreviation only for single period
            if j == i + 1 and ch == ".":
                prefix = raw_text[seg_start : i + 1]
                # Decimal number check (e.g. 2.5 mg)
                if i > 0 and raw_text[i - 1].isdigit() and j < n and raw_text[j].isdigit():
                    i = j
                    continue
                if _ABBREV_RE.search(prefix):
                    i = j
                    continue

            # Sentence breaks if followed by end-of-text or whitespace
            if j >= n or raw_text[j].isspace():
                _emit(j)
                i = j
                continue
            i = j
            continue

        i += 1

    if seg_start < n:
        _emit(n)

    return spans
