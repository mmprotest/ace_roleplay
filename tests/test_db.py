from __future__ import annotations

from ace_roleplay.db import PlaybookStore
from ace_roleplay.schema import Section


def test_add_and_search(store: PlaybookStore) -> None:
    bullet = store.add_bullet(Section.PERSONA, "Aria watches the skyline.", ["voice", "skyline"])
    results = store.search(text="skyline")
    assert any(result.id == bullet.id for result in results)


def test_refine_updates_timestamp(store: PlaybookStore) -> None:
    bullet = store.add_bullet(Section.TACTICS, "Offer options.", ["choice"])
    refined = store.refine_bullet(bullet.id, new_text="Offer vivid options.")
    assert refined.text == "Offer vivid options."
    assert refined.updated_at >= bullet.updated_at
