"""Context retrieval logic."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Sequence, Tuple


from .config import Settings
from .db import PlaybookStore
from .schema import Bullet, RetrievalQuery, Section, ensure_tags


@dataclass(frozen=True)
class RetrievedContext:
    persona: List[Bullet]
    tactics: List[Bullet]
    continuity: List[Bullet]
    antipatterns: List[Bullet]
    user_prefs: List[Bullet]

    def all_bullets(self) -> List[Bullet]:
        return [
            *self.persona,
            *self.tactics,
            *self.continuity,
            *self.antipatterns,
            *self.user_prefs,
        ]


def select_context(
    store: PlaybookStore,
    query: RetrievalQuery,
    settings: Settings,
) -> RetrievedContext:
    """Return a context bundle using deterministic ranking."""

    persona = store.list_bullets(Section.PERSONA)
    if settings.k_persona:
        persona = persona[: settings.k_persona]

    antipatterns = store.list_bullets(Section.ANTIPATTERNS)
    if settings.k_antipatterns:
        antipatterns = antipatterns[: settings.k_antipatterns]
    user_prefs = store.list_bullets(Section.USER_PREFS)

    tags = ensure_tags(query.tags + [query.phase or "", query.emotion or ""])
    tag_set = set(tags)

    tactics = _ranked_section(store, Section.TACTICS, tag_set, query, settings.k_tactics)
    continuity = _ranked_section(store, Section.CONTINUITY, tag_set, query, settings.k_continuity)

    return RetrievedContext(
        persona=persona,
        tactics=tactics,
        continuity=continuity,
        antipatterns=antipatterns,
        user_prefs=user_prefs,
    )


def _ranked_section(
    store: PlaybookStore,
    section: Section,
    tag_set: Iterable[str],
    query: RetrievalQuery,
    limit: int,
) -> List[Bullet]:
    candidates = store.list_bullets(section)
    scores: List[Tuple[float, Bullet]] = []
    for bullet in candidates:
        score = _score_bullet(bullet, tag_set, query)
        scores.append((score, bullet))
    scores.sort(key=lambda item: (-item[0], bullet_sort_key(item[1])))
    return [bullet for score, bullet in scores[:limit]]


def bullet_sort_key(bullet: Bullet) -> Tuple[str, str]:
    return (bullet.created_at, bullet.id)


def _score_bullet(bullet: Bullet, tag_set: Iterable[str], query: RetrievalQuery) -> float:
    overlap = _jaccard(tag_set, bullet.tags)
    helpful_score = _z_score(bullet.helpful_count)
    recency = _recency_score(bullet.last_used_at)
    text_score = _text_score(bullet.text, query.free_text)
    harmful_penalty = 0.05 * bullet.harmful_count
    return max(0.0, 0.5 * text_score + 0.3 * overlap + 0.1 * helpful_score + 0.1 * recency - harmful_penalty)


def _jaccard(tags_a: Iterable[str], tags_b: Sequence[str]) -> float:
    set_a = {tag for tag in tags_a if tag}
    set_b = {tag for tag in tags_b if tag}
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union else 0.0


def _z_score(value: int) -> float:
    if value <= 0:
        return 0.0
    return min(3.0, math.log1p(value)) / 3.0


def _recency_score(last_used_at: str | None) -> float:
    if not last_used_at:
        return 0.0
    try:
        last_used = datetime.fromisoformat(last_used_at.replace("Z", ""))
    except (ValueError, TypeError, AttributeError):
        return 0.0
    delta = datetime.utcnow() - last_used
    days = max(delta.total_seconds() / 86400, 0.0)
    return max(0.0, 1.0 - min(days / 30, 1.0))


def _text_score(text: str, free_text: str | None) -> float:
    if not free_text:
        return 0.0
    lowered = text.lower()
    tokens = [token for token in free_text.lower().split() if token]
    if not tokens:
        return 0.0
    matches = sum(1 for token in tokens if token in lowered)
    return matches / len(tokens)


__all__ = ["RetrievedContext", "select_context"]
