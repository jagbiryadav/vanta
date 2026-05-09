from __future__ import annotations

import asyncio
import logging
import time
from collections import deque

import numpy as np

from assistant.audio.input import MicrophoneStream
from assistant.config import AudioConfig, VADConfig
from assistant.stt.vad import EnergyVAD

logger = logging.getLogger(__name__)


class SpeechRecorder:
    def __init__(self, audio_config: AudioConfig, vad_config: VADConfig) -> None:
        self.audio_config = audio_config
        self.vad_config = vad_config
        self.vad = EnergyVAD(vad_config, audio_config)

    async def record_until_silence(self, stream: MicrophoneStream) -> np.ndarray:
        self.vad.reset()
        frames: list[np.ndarray] = []
        pre_roll_frames = max(1, self.vad_config.pre_roll_ms // self.audio_config.frame_ms)
        pre_roll: deque[np.ndarray] = deque(maxlen=pre_roll_frames)
        started_at = time.monotonic()

        while True:
            frame = await stream.read()
            frame = np.asarray(frame, dtype=np.float32)
            pre_roll.append(frame)
            speech = self.vad.accept(frame)
            if self.vad_config.debug:
                level = self.vad.rms(frame)
                bar = "#" * min(30, int(level * 500))
                logger.listen(
                    "level=%.4f %-30s threshold=%.4f silence=%.1fs",
                    level,
                    bar,
                    self.vad.current_threshold(),
                    self.vad.state.silence_ms / 1000,
                )

            if self.vad.state.started and not frames:
                frames.extend(pre_roll)
                logger.listen("Speech detected")
            elif self.vad.state.started:
                frames.append(frame)

            elapsed = time.monotonic() - started_at
            if self.vad.should_stop():
                logger.listen("Silence %.1fs; ending capture", self.vad.state.silence_ms / 1000)
                break
            if elapsed >= self.vad_config.max_record_seconds:
                logger.listen("Max recording duration reached")
                break

            if not speech:
                await asyncio.sleep(0)

        if not frames:
            return np.array([], dtype=np.float32)
        return np.concatenate([frame.reshape(-1) for frame in frames]).astype("float32")
