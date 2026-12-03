from __future__ import annotations

import re
from typing import Literal

AssertionLabel = Literal[
    "PRESENT",
    "NEGATED",
    "HYPOTHETICAL",
    "HISTORICAL",
    "PRE_EXISTING",
    "UNCERTAIN",
]

# Pseudo-negations must not trigger NEGATED
_PSEUDO_NEG_RE = re.compile(
    r"\b(?:no longer|not only|without fail|no wonder|not just|no doubt)\b",
    re.IGNORECASE,
)

_PRE_EXISTING_RE = re.compile(
    r"\b(?:before starting|before taking|before i started|before i took|prior to starting|prior to taking|"
    r"already had|had .{0,40} before|pre-?existing|history of .{0,30} before)\b",
    re.IGNORECASE,
)

_HYPOTHETICAL_RE = re.compile(
    r"\b(?:could this|could it|might cause|may cause|would this|if i get|if i develop|"
    r"afraid of|worried about|risk of|wondering if|wonder if)\b",
    re.IGNORECASE,
)

_NEGATED_LEFT_RE = re.compile(
    r"\b(?:no|not|never|without|denies|denied|didn't|did not|haven't|hasn't|hadn't|doesn't|do not|don't|none|free of|zero)\b",
    re.IGNORECASE,
)

_NEGATED_RIGHT_RE = re.compile(
    r"\b(?:was absent|were absent|ruled out|did not occur|never happened|not present)\b",
    re.IGNORECASE,
)

_HISTORICAL_RE = re.compile(
    r"\b(?:years ago|months ago|used to have|in the past|previously had|had .{0,30} years back)\b",
    re.IGNORECASE,
)

_UNCERTAIN_RE = re.compile(
    r"\b(?:maybe|possibly|probably|not sure if|unsure|uncertain|suspect|might be|could be)\b|\?",
    re.IGNORECASE,
)

_SCOPE_TERM_RE = re.compile(r"\b(?:but|however|although|though|except|yet)\b|[.;!]", re.IGNORECASE)


def _clause_bounds(text: str, target_start: int, target_end: int, sent_start: int, sent_end: int) -> tuple[int, int]:
    """Find tight clause boundaries within the sentence around [target_start, target_end]."""
    left_slice = text[sent_start:target_start]
    c_start = sent_start
    for m in _SCOPE_TERM_RE.finditer(left_slice):
        c_start = sent_start + m.end()

    right_slice = text[target_end:sent_end]
    c_end = sent_end
    m = _SCOPE_TERM_RE.search(right_slice)
    if m:
        c_end = target_end + m.start()
    return c_start, c_end


def classify_assertion(
    raw_text: str,
    target_start: int,
    target_end: int,
    sent_start: int,
    sent_end: int,
    drug_text: str | None = None,
) -> tuple[AssertionLabel, str | None]:
    """Deterministic ConText-style assertion classifier returning (label, matched_cue)."""
    c_start, c_end = _clause_bounds(raw_text, target_start, target_end, sent_start, sent_end)
    clause = raw_text[c_start:c_end]
    left_ctx = raw_text[c_start:target_start]
    right_ctx = raw_text[target_end:c_end]

    # Mask pseudo-negations before checking negation triggers
    masked_clause = _PSEUDO_NEG_RE.sub(lambda m: " " * len(m.group(0)), clause)
    masked_left = _PSEUDO_NEG_RE.sub(lambda m: " " * len(m.group(0)), left_ctx)

    # 1. Pre-existing relative to medication
    m_pre = _PRE_EXISTING_RE.search(clause)
    if m_pre:
        return "PRE_EXISTING", m_pre.group(0)

    # Also check full sentence for "before starting <drug>" when target precedes the cue
    full_sent = raw_text[sent_start:sent_end]
    if drug_text and re.search(rf"\b(?:before|prior to)\s+(?:starting|taking)\s+{re.escape(drug_text)}\b", full_sent, re.IGNORECASE):
        m_rel = re.search(r"\b(?:before|prior to)\s+(?:starting|taking)\s+\S+", full_sent, re.IGNORECASE)
        if m_rel and target_start < sent_start + m_rel.start():
            return "PRE_EXISTING", m_rel.group(0)

    # 2. Hypothetical
    m_hyp = _HYPOTHETICAL_RE.search(clause)
    if m_hyp:
        return "HYPOTHETICAL", m_hyp.group(0)

    # 3. Negated (left window or explicit right-window negation)
    m_neg_l = _NEGATED_LEFT_RE.search(masked_left)
    if m_neg_l:
        return "NEGATED", m_neg_l.group(0)
    m_neg_r = _NEGATED_RIGHT_RE.search(right_ctx)
    if m_neg_r:
        return "NEGATED", m_neg_r.group(0)

    # 4. Historical
    m_hist = _HISTORICAL_RE.search(masked_clause)
    if m_hist:
        return "HISTORICAL", m_hist.group(0)

    # 5. Uncertain
    m_unc = _UNCERTAIN_RE.search(masked_clause)
    if m_unc:
        return "UNCERTAIN", m_unc.group(0)

    return "PRESENT", None
