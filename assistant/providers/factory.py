from __future__ import annotations

import os

from assistant.config import AppConfig
from assistant.providers.base import AIProvider
from assistant.providers.gemini_api import GeminiAPIProvider
from assistant.providers.gemini_cli import GeminiCLIProvider
from assistant.providers.nim import NVIDIACompatibleProvider
from assistant.providers.vanta import VantaProvider


def create_provider(config: AppConfig) -> AIProvider:
    provider = config.provider.active.lower()
    if provider == "auto":
        if os.getenv(config.provider.gemini_api_key_env) or os.getenv("GOOGLE_API_KEY"):
            return GeminiAPIProvider(config.provider)
        return GeminiCLIProvider(config.provider)
    if provider in {"gemini", "gemini_cli", "cli"}:
        return GeminiCLIProvider(config.provider)
    if provider in {"gemini_api", "api"}:
        return GeminiAPIProvider(config.provider)
    if provider == "vanta":
        return VantaProvider()
    if provider in {"nim", "nvidia-nim", "openai-compatible"}:
        return NVIDIACompatibleProvider()
    raise ValueError(f"Unknown provider: {config.provider.active}")
