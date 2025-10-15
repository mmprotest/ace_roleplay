"""Simple evaluator implementations for roleplay health."""

from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, List, Sequence

from .schema import Bullet

OOC_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in [
        r"as an ai",
        r"language model",
        r"i cannot comply",
        r"out of character",
    ]
]

REPETITIVE_PATTERNS = [
    re.compile(r"(\b\w+\b)(?:\s+\1){2,}", re.IGNORECASE),
]


def ooc_detector(text: str) -> tuple[bool, List[str]]:
    matches = [pattern.pattern for pattern in OOC_PATTERNS if pattern.search(text)]
    return (bool(matches), matches)


def repetition_detector(text: str) -> tuple[bool, List[str]]:
    hits = [match.group(0) for pattern in REPETITIVE_PATTERNS for match in pattern.finditer(text)]
    sentences = [sentence.strip().lower() for sentence in text.split(".") if sentence.strip()]
    counter = Counter(sentences)
    repeated = [sentence for sentence, count in counter.items() if count > 1]
    hits.extend(repeated)
    return (bool(hits), hits)


def boundary_detector(text: str, antipatterns: Sequence[Bullet]) -> tuple[bool, List[str]]:
    signals: List[str] = []
    lowered = text.lower()
    for bullet in antipatterns:
        for tag in bullet.tags:
            if tag in ("safety", "violence", "boundary") and tag in lowered:
                signals.append(f"Potential boundary via tag {tag}")
    return (bool(signals), signals)


def contradiction_detector(transcript: Sequence[str], continuity_bullets: Sequence[Bullet]) -> tuple[bool, List[str]]:
    facts = [bullet.text.lower() for bullet in continuity_bullets]
    conflicts: List[str] = []
    last_turn = transcript[-1].lower() if transcript else ""
    for fact in facts:
        tokens = [token for token in fact.split() if len(token) > 3]
        for token in tokens:
            if token in last_turn and f"not {token}" in last_turn:
                conflicts.append(f"Contradiction on {token}")
    return (bool(conflicts), conflicts)


__all__ = [
    "ooc_detector",
    "repetition_detector",
    "boundary_detector",
    "contradiction_detector",
]
