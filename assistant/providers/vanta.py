from __future__ import annotations

from collections.abc import AsyncIterator

from assistant.providers.base import AIProvider, ProviderMessage


class VantaProvider(AIProvider):
    name = "vanta"

    async def stream_response(self, prompt: str, history: list[ProviderMessage] | None = None) -> AsyncIterator[str]:
        del prompt, history
        raise NotImplementedError("Vanta provider is reserved for V2 provider wiring")
