from __future__ import annotations

import asyncio
import logging

import numpy as np

from assistant.audio.input import MicrophoneStream
from assistant.config import AudioConfig, VADConfig
from assistant.stt.vad import EnergyVAD

logger = logging.getLogger(__name__)


class InterruptionMonitor:
    def __init__(self, audio_config: AudioConfig, vad_config: VADConfig) -> None:
        self.vad = EnergyVAD(vad_config, audio_config)
        self._frames_needed = max(1, min(2, vad_config.min_speech_ms // audio_config.frame_ms))

    async def wait_for_user_speech(self, stream: MicrophoneStream, stop: asyncio.Event) -> None:
        speech_frames = 0
        self.vad.reset()
        while not stop.is_set():
            frame = await stream.read()
            if self.vad.is_speech(np.asarray(frame, dtype=np.float32)):
                speech_frames += 1
                if speech_frames >= self._frames_needed:
                    logger.listen("Interruption detected")
                    return
            else:
                speech_frames = 0
            await asyncio.sleep(0)


STOP_PHRASES = (
    "stop",
    "cancel",
    "hold on",
    "wait",
    "never mind",
    "that's enough",
    "that is enough",
    "enough",
    "stop talking",
    "stop that",
)


def is_stop_phrase(text: str) -> bool:
    normalized = " ".join(text.lower().strip().split())
    return any(phrase in normalized for phrase in STOP_PHRASES)
