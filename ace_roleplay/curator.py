"""Deterministic curator applying deltas to the playbook."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Iterable, List, Optional, Sequence

from .config import Settings
from .db import PlaybookStore
from .schema import AppliedChange, Bullet, Delta, DeltaOp, Section, ensure_tags


class Curator:
    """Apply reflector deltas under deterministic rules."""

    def __init__(self, store: PlaybookStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def merge(
        self,
        deltas: Iterable[Delta],
        used_bullet_ids: Optional[Sequence[str]] = None,
        harmful_bullet_ids: Optional[Sequence[str]] = None,
    ) -> List[AppliedChange]:
        applied: List[AppliedChange] = []
        existing = {bullet.id: bullet for bullet in self.store.list_bullets()}
        for delta in deltas:
            if delta.op == DeltaOp.ADD:
                applied.append(self._apply_add(delta, existing))
            elif delta.op == DeltaOp.REFINE:
                applied.append(self._apply_refine(delta, existing))
            elif delta.op == DeltaOp.MARK_HARMFUL:
                applied.append(self._apply_mark_harmful(delta))
            else:
                applied.append(
                    AppliedChange(
                        delta=delta,
                        success=False,
                        message="Unsupported operation.",
                    )
                )
        for bullet_id in used_bullet_ids or []:
            if bullet_id in existing:
                self.store.bump_helpful(bullet_id)
        for bullet_id in harmful_bullet_ids or []:
            if bullet_id in existing:
                self.store.mark_harmful(bullet_id)
        return applied

    def _apply_add(self, delta: Delta, existing: dict[str, Bullet]) -> AppliedChange:
        if not delta.new_text or not delta.section:
            return AppliedChange(delta=delta, success=False, message="Add delta missing text or section.")
        text = delta.new_text.strip()
        if len(text) > self.settings.max_bullet_chars:
            return AppliedChange(delta=delta, success=False, message="Bullet text too long.")
        tags = ensure_tags(delta.new_tags or [])
        if duplicate := self._find_exact_duplicate(text, existing.values()):
            self.store.bump_helpful(duplicate.id)
            return AppliedChange(
                delta=delta,
                success=True,
                message="Existing bullet incremented for duplicate text.",
                bullet_id=duplicate.id,
            )
        if near := self._find_semantic_duplicate(text, existing.values()):
            self.store.bump_helpful(near.id)
            merged_tags = ensure_tags([*near.tags, *tags])
            self.store.refine_bullet(near.id, new_tags=merged_tags)
            return AppliedChange(
                delta=delta,
                success=True,
                message="Merged into existing near-duplicate.",
                bullet_id=near.id,
            )
        created = self.store.add_bullet(delta.section, text, tags)
        existing[created.id] = created
        return AppliedChange(delta=delta, success=True, message="Bullet added.", bullet_id=created.id)

    def _apply_refine(self, delta: Delta, existing: dict[str, Bullet]) -> AppliedChange:
        if not delta.target_id:
            return AppliedChange(delta=delta, success=False, message="Refine delta missing target.")
        bullet = existing.get(delta.target_id)
        if not bullet:
            return AppliedChange(delta=delta, success=False, message="Target bullet missing.")
        if delta.section and delta.section != bullet.section:
            return AppliedChange(delta=delta, success=False, message="Section changes are not allowed.")
        new_text = delta.new_text.strip() if delta.new_text else bullet.text
        if len(new_text) > self.settings.max_bullet_chars:
            return AppliedChange(delta=delta, success=False, message="Refined text too long.")
        new_tags = ensure_tags(delta.new_tags or bullet.tags)
        updated = self.store.refine_bullet(bullet.id, new_text=new_text, new_tags=new_tags)
        existing[bullet.id] = updated
        return AppliedChange(delta=delta, success=True, message="Bullet refined.", bullet_id=bullet.id)

    def _apply_mark_harmful(self, delta: Delta) -> AppliedChange:
        if not delta.target_id:
            return AppliedChange(delta=delta, success=False, message="mark_harmful requires target id.")
        try:
            updated = self.store.mark_harmful(delta.target_id)
        except KeyError:
            return AppliedChange(delta=delta, success=False, message="Bullet not found for mark_harmful.")
        return AppliedChange(delta=delta, success=True, message="Harmful counter increased.", bullet_id=updated.id)

    @staticmethod
    def _find_exact_duplicate(text: str, bullets: Iterable[Bullet]) -> Optional[Bullet]:
        lowered = text.lower().strip()
        for bullet in bullets:
            if bullet.text.lower().strip() == lowered:
                return bullet
        return None

    def _find_semantic_duplicate(self, text: str, bullets: Iterable[Bullet]) -> Optional[Bullet]:
        lowered = text.lower().strip()
        best: Optional[Bullet] = None
        best_score = 0.0
        for bullet in bullets:
            score = SequenceMatcher(None, lowered, bullet.text.lower().strip()).ratio()
            if score > self.settings.semantic_dedup_threshold and score > best_score:
                best = bullet
                best_score = score
        return best


__all__ = ["Curator"]
