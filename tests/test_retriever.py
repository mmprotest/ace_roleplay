from __future__ import annotations

from ace_roleplay.config import Settings
from ace_roleplay.db import PlaybookStore
from ace_roleplay.retriever import select_context
from ace_roleplay.schema import RetrievalQuery, Section


def test_retrieval_prioritises_matching_tags(seeded_store: PlaybookStore, settings: Settings) -> None:
    query = RetrievalQuery(tags=["danger"], phase="mid", emotion="tense", free_text="danger plan")
    context = select_context(seeded_store, query, settings)
    assert context.persona
    assert any("danger" in bullet.tags for bullet in context.tactics)
    assert len(context.tactics) <= settings.k_tactics
