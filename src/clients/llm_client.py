from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.request import Request, urlopen

from src.config.settings import Settings


class LLMClient:
    """Minimal OpenAI-compatible chat completions client using only the standard library."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def aclose(self) -> None:
        return None

    async def compare_rules(self, prompt: str) -> dict[str, Any]:
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")

        payload = json.dumps(
            {
                "model": self.settings.openai_model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You are a precise market settlement rule comparator. Output strict JSON only."},
                    {"role": "user", "content": prompt},
                ],
            }
        ).encode("utf-8")

        def _request() -> dict[str, Any]:
            request = Request(
                f"{self.settings.openai_api_base}/chat/completions",
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urlopen(request, timeout=45) as response:
                data = json.loads(response.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            return json.loads(content) if isinstance(content, str) else content

        return await asyncio.to_thread(_request)
