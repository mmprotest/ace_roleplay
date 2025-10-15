from __future__ import annotations

from ace_roleplay.config import Settings
from ace_roleplay.curator import Curator
from ace_roleplay.db import PlaybookStore
from ace_roleplay.schema import Delta, DeltaOp, Section


def test_add_delta_deduplicates(store: PlaybookStore, settings: Settings) -> None:
    curator = Curator(store, settings)
    existing = store.add_bullet(Section.TACTICS, "Mirror the user's tone.", ["rapport"])
    delta = Delta(op=DeltaOp.ADD, section=Section.TACTICS, new_text="Mirror the user's tone.", new_tags=["rapport"], rationale="dup")
    result = curator.merge([delta])
    assert result[0].success
    assert result[0].bullet_id == existing.id


def test_refine_updates_text(store: PlaybookStore, settings: Settings) -> None:
    curator = Curator(store, settings)
    bullet = store.add_bullet(Section.PERSONA, "Aria speaks softly.", ["voice"])
    delta = Delta(op=DeltaOp.REFINE, target_id=bullet.id, new_text="Aria speaks softly but confidently.", rationale="clarify")
    result = curator.merge([delta])
    assert result[0].success
    updated = store.get_bullet(bullet.id)
    assert "confidently" in updated.text
