from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProviderMessage:
    role: str
    content: str


class AIProvider(ABC):
    name: str

    @abstractmethod
    async def stream_response(self, prompt: str, history: list[ProviderMessage] | None = None) -> AsyncIterator[str]:
        raise NotImplementedError
