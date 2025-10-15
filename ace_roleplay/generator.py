"""Deterministic generator that can optionally call an LLM."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

from jinja2 import Template

from .config import Settings
from .llm import OpenAIClient
from .retriever import RetrievedContext
from .schema import GenerationTrace


@dataclass
class GeneratorOutput:
    text: str
    trace: GenerationTrace


class Generator:
    """Produce assistant replies using the retrieved context."""

    def __init__(self, settings: Settings, llm_client: Optional[OpenAIClient] = None) -> None:
        self.settings = settings
        self.llm_client = llm_client
        template_path = Path(__file__).resolve().parent / "prompts" / "generator.txt"
        template_text = Template(template_path.read_text(encoding="utf-8"))
        self.template = template_text

    def generate_reply(
        self,
        user_message: str,
        context: RetrievedContext,
        model: Optional[str] = None,
        stream: bool = False,
    ) -> GeneratorOutput:
        prompt = self._build_prompt(user_message, context)
        if self.llm_client:
            messages = [
                {"role": "system", "content": prompt["system"]},
                {"role": "user", "content": prompt["user"]},
            ]
            response = self.llm_client.chat(
                messages=messages,
                model=model or self.settings.model,
                stream=stream,
            )
            text = response["text"]
            trace = self._trace_from_response(response.get("trace"), context)
            return GeneratorOutput(text=text, trace=trace)
        text = self._fallback_response(user_message, context)
        trace = self._heuristic_trace(text, context)
        return GeneratorOutput(text=text, trace=trace)

    def _build_prompt(self, user_message: str, context: RetrievedContext) -> dict:
        def block(bullets: Sequence) -> str:
            if not bullets:
                return "-"
            formatted = [f"- [{', '.join(b.tags)}] {b.text}" for b in bullets]
            examples: List[str] = []
            for bullet in bullets:
                if bullet.examples:
                    examples.extend(bullet.examples[:2])
            if examples:
                formatted.extend(f"  * example: {ex}" for ex in examples[:2])
            return "\n".join(formatted)

        rendered = self.template.render(
            persona_block=block(context.persona),
            tactics_block=block(context.tactics),
            continuity_block=block(context.continuity),
            antipatterns_block=block(context.antipatterns),
            user_prefs_block=block(context.user_prefs),
        )
        return {
            "system": rendered.split("Context:")[0].strip(),
            "user": f"User message: {user_message}\n{rendered.split('Context:')[1].strip()}",
        }

    def _fallback_response(self, user_message: str, context: RetrievedContext) -> str:
        persona_hint = context.persona[0].text if context.persona else ""
        continuity_hint = context.continuity[0].text if context.continuity else ""
        tactic_hint = context.tactics[0].text if context.tactics else ""
        preference_hint = context.user_prefs[0].text if context.user_prefs else ""
        hook = "What do you do next?"
        lines = [
            persona_hint.split(".")[0].strip(),
            f"I lean closer and note: {continuity_hint}" if continuity_hint else "",
            f"Given the moment, {tactic_hint.lower()}" if tactic_hint else "",
            f"{preference_hint}" if preference_hint else "",
            f"Your call now—{hook}",
        ]
        lines = [line for line in lines if line]
        return " ".join(lines) + f" ({user_message.strip()})"

    def _heuristic_trace(self, text: str, context: RetrievedContext) -> GenerationTrace:
        used_ids = [bullet.id for bullet in context.all_bullets() if self._matches(text, bullet.text, bullet.tags)]
        if not used_ids:
            used_ids = [bullet.id for bullet in context.persona[:2]]
        return GenerationTrace(used_bullet_ids=used_ids, misled_bullet_ids=[], rule_violations=[], token_usage={})

    def _trace_from_response(self, payload: Optional[dict], context: RetrievedContext) -> GenerationTrace:
        if not payload:
            return self._heuristic_trace("", context)
        return GenerationTrace(
            used_bullet_ids=list(payload.get("used_bullet_ids", [])),
            misled_bullet_ids=list(payload.get("misled_bullet_ids", [])),
            rule_violations=list(payload.get("notes", [])),
            token_usage={},
        )

    @staticmethod
    def _matches(text: str, bullet_text: str, tags: Iterable[str]) -> bool:
        lowered = text.lower()
        for token in bullet_text.lower().split():
            if token and token in lowered:
                return True
        for tag in tags:
            if tag in lowered:
                return True
        return False


__all__ = ["Generator", "GeneratorOutput"]
