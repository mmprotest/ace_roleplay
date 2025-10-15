"""Very small subset of Jinja2's Template API."""

from __future__ import annotations

from typing import Any


class Template:
    def __init__(self, template: str) -> None:
        self.template = template

    def render(self, **context: Any) -> str:
        result = self.template
        for key, value in context.items():
            placeholder = "{{ " + key + " }}"
            result = result.replace(placeholder, str(value))
        return result


__all__ = ["Template"]
