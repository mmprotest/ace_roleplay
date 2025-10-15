from __future__ import annotations
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from pathlib import Path
from typing import Iterator

import pytest

from ace_roleplay.config import Settings
from ace_roleplay.db import PlaybookStore
from ace_roleplay.schema import Section


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "playbook.db"
    return Settings(
        model="test-model",
        base_url=None,
        api_key=None,
        db_path=db_path,
        reflection_every_n_turns=2,
        reflection_window_size=4,
        k_tactics=3,
        k_continuity=3,
        k_persona=None,
        k_antipatterns=None,
        max_bullet_chars=240,
        semantic_dedup_threshold=0.8,
        enable_minhash=False,
    )


@pytest.fixture()
def store(settings: Settings) -> Iterator[PlaybookStore]:
    store = PlaybookStore(settings.db_path)
    yield store
    store.close()


@pytest.fixture()
def seeded_store(store: PlaybookStore) -> PlaybookStore:
    store.add_bullet(Section.PERSONA, "Aria keeps her cool under pressure.", ["voice", "calm"])
    store.add_bullet(Section.TACTICS, "Offer a safe path forward when danger rises.", ["danger", "plan"])
    store.add_bullet(Section.TACTICS, "Mirror the user's tone within two sentences.", ["rapport"])
    store.add_bullet(Section.CONTINUITY, "Debt owed to Juno remains unresolved.", ["juno", "debt"])
    store.add_bullet(Section.ANTIPATTERNS, "Stay in character and avoid meta talk.", ["ooc"])
    store.add_bullet(Section.USER_PREFS, "User likes neon imagery and gentle flirting.", ["ambience"])
    return store
