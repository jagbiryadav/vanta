from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from assistant.config import AppConfig
from assistant.providers.factory import create_provider
from assistant.providers.gemini_api import GeminiAPIProvider
from assistant.providers.gemini_cli import GeminiCLIProvider, profile_cli_once
from assistant.stt.transcriber import FasterWhisperTranscriber
from assistant.tts.engine import PiperTTSEngine, create_tts_engine

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BenchmarkReport:
    whisper_load_seconds: float | None = None
    whisper_empty_transcribe_seconds: float | None = None
    gemini_first_chunk_seconds: float | None = None
    gemini_total_seconds: float | None = None
    gemini_chars: int = 0
    provider_name: str = ""
    provider_profile: dict[str, object] | None = None
    provider_comparison: dict[str, dict[str, object]] | None = None
    first_speech_ready_seconds: float | None = None
    tts_warmup_seconds: float | None = None
    ram_mb: float | None = None
    cpu_percent: float | None = None
    errors: list[str] | None = None

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


async def run_benchmarks(config: AppConfig, include_models: bool = True) -> BenchmarkReport:
    errors: list[str] = []
    report = BenchmarkReport(errors=errors)

    try:
        import psutil

        process = psutil.Process()
        process.cpu_percent(interval=None)
    except Exception:
        process = None

    if include_models:
        transcriber = FasterWhisperTranscriber(config.stt)
        try:
            started = time.perf_counter()
            await transcriber.load()
            report.whisper_load_seconds = time.perf_counter() - started

            started = time.perf_counter()
            await transcriber.transcribe(np.zeros(config.audio.sample_rate, dtype=np.float32))
            report.whisper_empty_transcribe_seconds = time.perf_counter() - started
        except Exception as exc:
            errors.append(f"whisper: {exc}")

        tts = create_tts_engine(config.tts, config.audio)
        if isinstance(tts, PiperTTSEngine):
            try:
                started = time.perf_counter()
                await tts.warmup()
                report.tts_warmup_seconds = time.perf_counter() - started
            except Exception as exc:
                errors.append(f"piper: {exc}")

    provider = create_provider(config)
    report.provider_name = provider.name
    try:
        started = time.perf_counter()
        first = None
        first_speech = None
        speech_buffer = ""
        chars = 0
        async for chunk in provider.stream_response("Reply with exactly: Vanta benchmark ok."):
            if first is None:
                first = time.perf_counter()
            chars += len(chunk)
            speech_buffer += chunk
            if first_speech is None and _speech_ready(speech_buffer, config.tts.min_chunk_chars):
                first_speech = time.perf_counter()
        report.gemini_first_chunk_seconds = None if first is None else first - started
        report.first_speech_ready_seconds = None if first_speech is None else first_speech - started
        report.gemini_total_seconds = time.perf_counter() - started
        report.gemini_chars = chars
        if isinstance(provider, GeminiCLIProvider) and provider.last_profile:
            report.provider_profile = provider.last_profile.to_dict()
        if isinstance(provider, GeminiAPIProvider) and provider.last_profile:
            report.provider_profile = provider.last_profile.to_dict()
    except Exception as exc:
        errors.append(f"gemini: {exc}")

    if process is not None:
        try:
            report.ram_mb = process.memory_info().rss / (1024 * 1024)
            report.cpu_percent = process.cpu_percent(interval=0.2)
        except Exception as exc:
            logger.debug("Unable to collect process metrics: %s", exc)

    return report


async def compare_gemini_providers(config: AppConfig) -> dict[str, dict[str, object]]:
    results: dict[str, dict[str, object]] = {}
    try:
        profile = await profile_cli_once(config.provider, "Reply with exactly: Vanta benchmark ok.")
        results["gemini_cli"] = profile.to_dict()
    except Exception as exc:
        results["gemini_cli"] = {"error": str(exc)}

    api = GeminiAPIProvider(config.provider)
    if api.available:
        started = time.perf_counter()
        first = None
        chars = 0
        try:
            async for chunk in api.stream_response("Reply with exactly: Vanta benchmark ok."):
                if first is None:
                    first = time.perf_counter()
                chars += len(chunk)
            results["gemini_api"] = {
                "first_chunk_seconds": None if first is None else first - started,
                "total_seconds": time.perf_counter() - started,
                "chars": chars,
                "profile": api.last_profile.to_dict() if api.last_profile else None,
            }
        except Exception as exc:
            results["gemini_api"] = {"error": str(exc)}
        finally:
            await api.close()
    else:
        results["gemini_api"] = {"error": f"{config.provider.gemini_api_key_env} / GOOGLE_API_KEY is not set"}

    return results


def _speech_ready(text: str, min_chars: int) -> bool:
    stripped = text.strip()
    return len(stripped) >= min_chars or stripped.endswith((".", "!", "?", "।"))


def save_benchmark(report: BenchmarkReport, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report.to_json(), encoding="utf-8")
    return target
