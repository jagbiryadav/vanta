from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from assistant.config import ProviderConfig
from assistant.providers.base import AIProvider, ProviderMessage

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class GeminiAPIProfile:
    model: str
    connect_seconds: float | None = None
    first_event_seconds: float | None = None
    total_seconds: float | None = None
    chars: int = 0
    status_code: int | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class GeminiAPIProvider(AIProvider):
    name = "gemini_api"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.api_key = os.getenv(config.gemini_api_key_env) or os.getenv("GOOGLE_API_KEY")
        self._client: httpx.AsyncClient | None = None
        self.last_profile: GeminiAPIProfile | None = None

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def stream_response(self, prompt: str, history: list[ProviderMessage] | None = None) -> AsyncIterator[str]:
        if not self.api_key:
            raise RuntimeError(f"Set {self.config.gemini_api_key_env} or GOOGLE_API_KEY to use Gemini API provider")

        client = self._get_client()
        url = (
            f"{self.config.gemini_api_base_url}/models/"
            f"{self.config.gemini_api_model}:streamGenerateContent"
        )
        params = {"alt": "sse", "key": self.api_key}
        payload = {
            "contents": _contents(prompt, history),
            "generationConfig": {
                "temperature": 0.5,
                "maxOutputTokens": 512,
            },
        }
        profile = GeminiAPIProfile(model=self.config.gemini_api_model)
        self.last_profile = profile
        started = time.perf_counter()

        logger.think("Running Gemini API stream")
        async with client.stream("POST", url, params=params, json=payload) as response:
            profile.connect_seconds = time.perf_counter() - started
            profile.status_code = response.status_code
            if response.status_code >= 400:
                body = await response.aread()
                raise RuntimeError(f"Gemini API failed {response.status_code}: {body.decode(errors='replace')}")

            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                text = _extract_text(json.loads(data))
                if not text:
                    continue
                if profile.first_event_seconds is None:
                    profile.first_event_seconds = time.perf_counter() - started
                profile.chars += len(text)
                print(text, end="", flush=True)
                yield text

        profile.total_seconds = time.perf_counter() - started

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.config.timeout_seconds, connect=5.0),
                headers={"Content-Type": "application/json"},
            )
        return self._client


def _contents(prompt: str, history: list[ProviderMessage] | None) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for message in history or []:
        role = "model" if message.role == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": message.content}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})
    return contents


def _extract_text(event: dict[str, Any]) -> str:
    parts = event.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    return "".join(str(part.get("text", "")) for part in parts)
