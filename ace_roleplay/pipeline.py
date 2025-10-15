"""Orchestrates the generator → reflector → curator loop."""

from __future__ import annotations

import logging
import re
from collections import deque
from typing import Deque, Iterable, List, Optional

from .config import Settings, get_settings
from .curator import Curator
from .db import PlaybookStore
from .evaluators import boundary_detector, contradiction_detector, ooc_detector, repetition_detector
from .generator import Generator, GeneratorOutput
from .reflector import Reflector
from .retriever import RetrievedContext, select_context
from .schema import AppliedChange, EvaluatorSignal, GenerationTrace, RetrievalQuery, TranscriptTurn, Section

logger = logging.getLogger(__name__)


class ChatSession:
    """Manage a multi-turn chat session with automatic reflection."""

    def __init__(
        self,
        store: Optional[PlaybookStore] = None,
        settings: Optional[Settings] = None,
        generator: Optional[Generator] = None,
        reflector: Optional[Reflector] = None,
        curator: Optional[Curator] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.store = store or PlaybookStore(self.settings.db_path)
        self.generator = generator or Generator(self.settings)
        self.reflector = reflector or Reflector()
        self.curator = curator or Curator(self.store, self.settings)
        self.transcript: Deque[TranscriptTurn] = deque(maxlen=50)
        self.turn_index = 0

    def chat_turn(
        self,
        user_message: str,
        phase: Optional[str] = None,
        emotion: Optional[str] = None,
        model: Optional[str] = None,
    ) -> dict:
        logger.debug("User turn", extra={"user_message": user_message})
        self.transcript.append(TranscriptTurn(role="user", content=user_message))
        query = self._build_query(user_message, phase, emotion)
        context = select_context(self.store, query, self.settings)
        generator_output = self.generator.generate_reply(user_message, context, model=model)
        assistant_text = generator_output.text
        self.transcript.append(TranscriptTurn(role="assistant", content=assistant_text))
        self.turn_index += 1

        signals = self._run_evaluators(generator_output, context)
        should_reflect = self._should_reflect(signals)
        applied_changes: List[AppliedChange] = []
        if should_reflect:
            logger.debug("Reflection triggered", extra={"turn": self.turn_index})
            window = list(self.transcript)[-self.settings.reflection_window_size :]
            deltas = self.reflector.reflect(window, generator_output.trace, signals)
            harmful_ids = self._harmful_ids_from_signals(signals, generator_output.trace)
            applied_changes = self.curator.merge(
                deltas,
                used_bullet_ids=generator_output.trace.used_bullet_ids,
                harmful_bullet_ids=harmful_ids,
            )
        else:
            self.curator.merge([], used_bullet_ids=generator_output.trace.used_bullet_ids)

        self._update_continuity(assistant_text)

        return {
            "assistant": assistant_text,
            "trace": generator_output.trace,
            "signals": signals,
            "applied_changes": applied_changes,
        }

    def _build_query(self, user_message: str, phase: Optional[str], emotion: Optional[str]) -> RetrievalQuery:
        tags = list(self._infer_tags(user_message))
        if phase:
            tags.append(phase)
        if emotion:
            tags.append(emotion)
        inferred_emotion = emotion or ("tense" if "!" in user_message else "calm")
        inferred_phase = phase or ("climax" if "now" in user_message.lower() else "mid")
        return RetrievalQuery(tags=tags, phase=inferred_phase, emotion=inferred_emotion, free_text=user_message)

    def _infer_tags(self, text: str) -> Iterable[str]:
        lowered = text.lower()
        if "fight" in lowered:
            yield "danger"
        if "plan" in lowered:
            yield "strategy"
        if "love" in lowered or "heart" in lowered:
            yield "romance"

    def _run_evaluators(self, output: GeneratorOutput, context: RetrievedContext) -> List[EvaluatorSignal]:
        ooc_hit, ooc_spans = ooc_detector(output.text)
        repetition_hit, repetition_spans = repetition_detector(output.text)
        boundary_hit, boundary_spans = boundary_detector(output.text, context.antipatterns)
        transcript_text = [turn.content for turn in list(self.transcript)]
        contradiction_hit, contradiction_spans = contradiction_detector(transcript_text, context.continuity)
        signals = [
            EvaluatorSignal(name="ooc", triggered=ooc_hit, details={"spans": ooc_spans}),
            EvaluatorSignal(name="repetition", triggered=repetition_hit, details={"spans": repetition_spans}),
            EvaluatorSignal(name="boundary", triggered=boundary_hit, details={"spans": boundary_spans}),
            EvaluatorSignal(name="contradiction", triggered=contradiction_hit, details={"fact": ",".join(contradiction_spans)}),
        ]
        return signals

    def _should_reflect(self, signals: Iterable[EvaluatorSignal]) -> bool:
        if self.turn_index % self.settings.reflection_every_n_turns == 0:
            return True
        return any(signal.triggered for signal in signals)

    def _harmful_ids_from_signals(self, signals: Iterable[EvaluatorSignal], trace: GenerationTrace) -> List[str]:
        harmful_signals = {signal.name for signal in signals if signal.triggered and signal.name in {"ooc", "boundary"}}
        if harmful_signals:
            return trace.used_bullet_ids
        return []

    def _update_continuity(self, assistant_text: str) -> None:
        names = {match.group(0) for match in re.finditer(r"\b[A-Z][a-z]{2,}\b", assistant_text)}
        existing = {bullet.text for bullet in self.store.list_bullets(Section.CONTINUITY)}
        for name in names:
            statement = f"Mentioned: {name}"
            if statement not in existing:
                self.store.add_bullet(Section.CONTINUITY, statement, tags=["auto", "continuity"])


__all__ = ["ChatSession"]
