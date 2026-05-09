from __future__ import annotations

from collections.abc import AsyncIterator

from assistant.providers.base import AIProvider, ProviderMessage


class NVIDIACompatibleProvider(AIProvider):
    name = "nim"

    async def stream_response(self, prompt: str, history: list[ProviderMessage] | None = None) -> AsyncIterator[str]:
        del prompt, history
        raise NotImplementedError("NVIDIA NIM/OpenAI-compatible streaming is reserved for V2 provider wiring")
