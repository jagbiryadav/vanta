from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import numpy as np

from assistant.config import STTConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    language: str | None = None
    duration: float | None = None


class FasterWhisperTranscriber:
    def __init__(self, config: STTConfig) -> None:
        self.config = config
        self.model: Any | None = None
        self.device, self.compute_type = self._select_runtime()

    def _select_runtime(self) -> tuple[str, str]:
        if self.config.device != "auto":
            device = self.config.device
        else:
            device = "cuda" if _cuda_available() else "cpu"
        compute_type = self.config.gpu_compute_type if device == "cuda" else self.config.cpu_compute_type
        return device, compute_type

    async def load(self) -> None:
        if self.model is not None:
            return
        logger.info(
            "Loading faster-whisper model=%s device=%s compute=%s",
            self.config.model_size,
            self.device,
            self.compute_type,
        )
        self.model = await asyncio.to_thread(self._load_sync)
        logger.info("Whisper model loaded")

    def _load_sync(self) -> Any:
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # pragma: no cover - dependency import
            raise RuntimeError("faster-whisper is required for local STT") from exc
        model_name = self.config.model_path or self.config.model_size
        return WhisperModel(model_name, device=self.device, compute_type=self.compute_type)

    async def transcribe(self, audio: np.ndarray) -> Transcript:
        if audio.size == 0:
            return Transcript(text="")
        await self.load()
        return await asyncio.to_thread(self._transcribe_sync, audio)

    def _transcribe_sync(self, audio: np.ndarray) -> Transcript:
        if self.model is None:
            raise RuntimeError("Whisper model is not loaded")

        language = self.config.language or None
        segments, info = self.model.transcribe(
            audio,
            language=language,
            beam_size=self.config.beam_size,
            vad_filter=self.config.vad_filter,
            condition_on_previous_text=False,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        return Transcript(
            text=text,
            language=getattr(info, "language", language),
            duration=getattr(info, "duration", None),
        )


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False
