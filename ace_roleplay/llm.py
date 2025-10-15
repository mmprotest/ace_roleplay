"""Lightweight OpenAI compatible client using urllib."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, Optional

from .config import Settings, get_settings


class OpenAIClient:
    """Synchronous OpenAI compatible HTTP client with basic retry."""

    def __init__(self, settings: Optional[Settings] = None, timeout: float = 30.0) -> None:
        self.settings = settings or get_settings()
        self.base_url = (self.settings.base_url or "https://api.openai.com/v1").rstrip("/")
        self.api_key = self.settings.api_key
        self.timeout = timeout

    def chat(
        self,
        messages: Iterable[Dict[str, Any]],
        model: Optional[str] = None,
        stream: bool = False,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> Dict[str, Any]:
        payload = {
            "model": model or self.settings.model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        url = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        data = json.dumps(payload).encode("utf-8")
        backoff = 1.0
        for attempt in range(3):
            request = urllib.request.Request(url, data=data, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read().decode("utf-8")
                    parsed = json.loads(body)
                    text = parsed.get("choices", [{}])[0].get("message", {}).get("content", "")
                    return {"text": text, "trace": None}
            except urllib.error.HTTPError as exc:  # pragma: no cover - network path
                if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                raise
            except urllib.error.URLError:  # pragma: no cover - network path
                if attempt < 2:
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                raise
        raise RuntimeError("Failed to reach OpenAI endpoint")


__all__ = ["OpenAIClient"]
