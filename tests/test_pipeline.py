from __future__ import annotations

from ace_roleplay.pipeline import ChatSession
from ace_roleplay.schema import Section


def test_chat_session_updates_counters(seeded_store, settings):
    session = ChatSession(store=seeded_store, settings=settings)
    session.chat_turn("We need a plan.")
    session.chat_turn("Now we act.")
    persona_bullets = seeded_store.list_bullets(Section.PERSONA)
    assert any(bullet.helpful_count > 0 for bullet in persona_bullets)
