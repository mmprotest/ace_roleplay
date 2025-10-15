from __future__ import annotations

from ace_roleplay.evaluators import boundary_detector, contradiction_detector, ooc_detector, repetition_detector
from ace_roleplay.schema import Bullet, Section


def make_bullet(section: Section, text: str, tags: list[str]) -> Bullet:
    return Bullet(
        id="id",
        section=section,
        text=text,
        tags=tags,
        helpful_count=0,
        harmful_count=0,
        examples=None,
        last_used_at=None,
        created_at="2024-01-01T00:00:00.000000Z",
        updated_at="2024-01-01T00:00:00.000000Z",
    )


def test_ooc_detector_flags_meta() -> None:
    triggered, spans = ooc_detector("As an AI I must decline.")
    assert triggered
    assert spans


def test_repetition_detector_identifies_repeats() -> None:
    triggered, spans = repetition_detector("Echo echo echo.")
    assert triggered


def test_boundary_detector_uses_antipattern_tags() -> None:
    bullet = make_bullet(Section.ANTIPATTERNS, "Avoid violence.", ["violence"])
    triggered, spans = boundary_detector("Violence is not described.", [bullet])
    assert triggered


def test_contradiction_detector_simple_conflict() -> None:
    continuity = [make_bullet(Section.CONTINUITY, "The vault is open.", ["vault"])]
    triggered, spans = contradiction_detector(["The vault is open", "The vault is not vault"], continuity)
    assert triggered
