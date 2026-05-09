from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from assistant.config import WakeWordConfig
from assistant.wakeword.metrics import record_wake_metric

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WakeWordHit:
    name: str
    score: float


class OpenWakeWordEngine:
    def __init__(self, config: WakeWordConfig) -> None:
        self.config = config
        self.model: Any | None = None
        self._last_hit = 0.0
        self._frame_index = 0
        self._listen_started = time.monotonic()

    async def load(self) -> None:
        if self.model is not None:
            return
        self.model = await asyncio.to_thread(self._load_sync)
        logger.info("OpenWakeWord engine loaded")

    def reset(self) -> None:
        self._frame_index = 0
        self._last_hit = 0.0
        self._listen_started = time.monotonic()
        if self.model is not None and hasattr(self.model, "reset"):
            try:
                self.model.reset()
            except Exception:
                logger.debug("OpenWakeWord model reset failed", exc_info=True)

    def _load_sync(self) -> Any:
        try:
            from openwakeword.model import Model
        except Exception as exc:  # pragma: no cover - dependency import
            raise RuntimeError("openwakeword is required for wake-word detection") from exc

        kwargs: dict[str, Any] = {}
        kwargs["inference_framework"] = self.config.inference_framework
        if self.config.model_paths:
            kwargs["wakeword_models"] = self.config.model_paths
        return Model(**kwargs)

    async def predict(self, frame: np.ndarray) -> WakeWordHit | None:
        await self.load()
        if self.model is None:
            return None
        self._frame_index += 1
        if self.config.sample_stride > 1 and self._frame_index % self.config.sample_stride:
            return None

        now = time.monotonic()
        if now - self._last_hit < self.config.cooldown_seconds:
            record_wake_metric("cooldown_suppressed")
            return None

        prediction = await asyncio.to_thread(self._predict_sync, frame)
        if not prediction:
            return None
        name, score = max(prediction.items(), key=lambda item: float(item[1]))
        if self.config.debug:
            logger.wake("wake scores: %s", {key: round(float(value), 3) for key, value in prediction.items()})
        if float(score) >= self.config.threshold:
            self._last_hit = now
            latency_ms = max(0.0, (now - self._listen_started) * 1000)
            record_wake_metric("trigger", name=name, score=float(score), latency_ms=latency_ms)
            return WakeWordHit(name=name, score=float(score))
        return None

    def _predict_sync(self, frame: np.ndarray) -> dict[str, float]:
        if self.model is None:
            return {}
        samples = frame.reshape(-1)
        int16_samples = np.clip(samples * 32767, -32768, 32767).astype(np.int16)
        return dict(self.model.predict(int16_samples))
