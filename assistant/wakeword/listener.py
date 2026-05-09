from __future__ import annotations

import logging

import numpy as np

from assistant.audio.input import MicrophoneStream
from assistant.wakeword.engine import OpenWakeWordEngine, WakeWordHit

logger = logging.getLogger(__name__)


class WakeWordListener:
    def __init__(self, engine: OpenWakeWordEngine) -> None:
        self.engine = engine

    async def wait_for_wake_word(self, stream: MicrophoneStream) -> WakeWordHit:
        logger.wake("Waiting for wake word")
        async for frame in stream.frames():
            hit = await self.engine.predict(np.asarray(frame, dtype=np.float32))
            if hit:
                display_name = self.engine.config.names[0] if self.engine.config.names else hit.name
                logger.wake("Wake word detected: %s (%.2f)", display_name, hit.score)
                if self.engine.config.debug and display_name != hit.name:
                    logger.debug("Wake model raw id: %s", hit.name)
                return hit
        raise RuntimeError("Microphone stream stopped before wake word was detected")
