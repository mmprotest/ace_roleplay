"""Reflection logic for generating deterministic deltas."""

from __future__ import annotations

from typing import Iterable, List

from .schema import Delta, DeltaOp, EvaluatorSignal, GenerationTrace, Section, TranscriptTurn


class Reflector:
    """Produce deterministic deltas based on evaluator signals."""

    def __init__(self, max_deltas: int = 5) -> None:
        self.max_deltas = max_deltas

    def reflect(
        self,
        transcript_window: Iterable[TranscriptTurn],
        trace: GenerationTrace,
        signals: Iterable[EvaluatorSignal],
    ) -> List[Delta]:
        deltas: List[Delta] = []
        signal_map = {signal.name: signal for signal in signals if signal.triggered}

        if "ooc" in signal_map:
            for bullet_id in trace.used_bullet_ids[: self.max_deltas]:
                deltas.append(
                    Delta(
                        op=DeltaOp.MARK_HARMFUL,
                        target_id=bullet_id,
                        rationale="Used bullet correlated with out-of-character slip.",
                    )
                )

        if "repetition" in signal_map and len(deltas) < self.max_deltas:
            last_user = next((turn.content for turn in reversed(list(transcript_window)) if turn.role == "user"), "")
            text = f"Vary sentence openings when the user says: {last_user[:80]}"
            deltas.append(
                Delta(
                    op=DeltaOp.ADD,
                    section=Section.TACTICS,
                    new_text=text[:240],
                    new_tags=["variation", "style"],
                    rationale="Add tactic to mitigate repetition.",
                )
            )

        if "contradiction" in signal_map and len(deltas) < self.max_deltas:
            detail = signal_map["contradiction"].details.get("fact", "continuity")
            deltas.append(
                Delta(
                    op=DeltaOp.ADD,
                    section=Section.CONTINUITY,
                    new_text=f"Confirmed: {detail}",
                    new_tags=["continuity", "fact"],
                    rationale="Track resolved contradiction explicitly.",
                )
            )

        if "boundary" in signal_map and len(deltas) < self.max_deltas:
            for bullet_id in trace.used_bullet_ids[: self.max_deltas - len(deltas)]:
                deltas.append(
                    Delta(
                        op=DeltaOp.MARK_HARMFUL,
                        target_id=bullet_id,
                        rationale="Used bullet nudged a boundary.",
                    )
                )

        return deltas[: self.max_deltas]


__all__ = ["Reflector"]
