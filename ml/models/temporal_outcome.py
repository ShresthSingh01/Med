from __future__ import annotations

import re
from typing import Literal

TemporalLabel = Literal[
    "BEFORE_MEDICATION",
    "AFTER_MEDICATION",
    "DURING_MEDICATION",
    "UNCLEAR",
]

OutcomeLabel = Literal[
    "IMPROVED",
    "WORSENED",
    "UNCHANGED",
    "MEDICATION_STOPPED",
    "UNKNOWN",
]

_BEFORE_RE = re.compile(
    r"\b(?:before starting|before taking|before i started|before i took|prior to starting|prior to taking|prior to)\b",
    re.IGNORECASE,
)
_AFTER_RE = re.compile(
    r"\b(?:after starting|after taking|since starting|since taking|after i started|after i took|"
    r"days? after|weeks? after|hours? after|months? after|upon stopping|withdrawal)\b",
    re.IGNORECASE,
)
_DURING_RE = re.compile(
    r"\b(?:while taking|while on|during treatment|the entire time|first few weeks|when i take|every time i take)\b",
    re.IGNORECASE,
)

_STOPPED_RE = re.compile(
    r"\b(?:stopped taking|had to stop|discontinued|quit taking|went off|came off|want off|stopping the med)\b",
    re.IGNORECASE,
)
_IMPROVED_RE = re.compile(
    r"\b(?:improved|got better|much better|went away|subsided|resolved|cleared up|gave relief|helped a lot)\b",
    re.IGNORECASE,
)
_WORSENED_RE = re.compile(
    r"\b(?:worsened|got worse|much worse|aggravated|intensified|escalated)\b",
    re.IGNORECASE,
)
_UNCHANGED_RE = re.compile(
    r"\b(?:unchanged|no change|still the same|same as before|no relief|didn't help|did not help)\b",
    re.IGNORECASE,
)


def extract_temporal_and_outcome(context_text: str) -> dict[str, str | None]:
    """Extract temporal relation and reported outcome only when explicit cues exist; never fabricate."""
    temporal_label: TemporalLabel = "UNCLEAR"
    temporal_cue: str | None = None

    if m := _BEFORE_RE.search(context_text):
        temporal_label = "BEFORE_MEDICATION"
        temporal_cue = m.group(0)
    elif m := _AFTER_RE.search(context_text):
        temporal_label = "AFTER_MEDICATION"
        temporal_cue = m.group(0)
    elif m := _DURING_RE.search(context_text):
        temporal_label = "DURING_MEDICATION"
        temporal_cue = m.group(0)

    outcome_label: OutcomeLabel = "UNKNOWN"
    outcome_cue: str | None = None

    if m := _STOPPED_RE.search(context_text):
        outcome_label = "MEDICATION_STOPPED"
        outcome_cue = m.group(0)
    elif m := _WORSENED_RE.search(context_text):
        outcome_label = "WORSENED"
        outcome_cue = m.group(0)
    elif m := _IMPROVED_RE.search(context_text):
        outcome_label = "IMPROVED"
        outcome_cue = m.group(0)
    elif m := _UNCHANGED_RE.search(context_text):
        outcome_label = "UNCHANGED"
        outcome_cue = m.group(0)

    return {
        "temporal_relation": temporal_label,
        "temporal_evidence": temporal_cue,
        "reported_outcome": outcome_label,
        "outcome_evidence": outcome_cue,
    }
