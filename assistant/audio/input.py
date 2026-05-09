from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from assistant.config import AudioConfig

logger = logging.getLogger(__name__)


class MicrophoneStream:
    """Async wrapper around a sounddevice InputStream callback."""

    def __init__(self, config: AudioConfig, queue_size: int = 64) -> None:
        self.config = config
        self.queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=queue_size)
        self._stream: Any | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._closed = asyncio.Event()

    async def start(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # pragma: no cover - depends on native runtime
            raise RuntimeError("sounddevice is required for microphone input") from exc

        self._loop = asyncio.get_running_loop()
        self._closed.clear()

        def callback(indata: Any, frames: int, time: Any, status: Any) -> None:
            if status:
                logger.debug("Audio input status: %s", status)
            if self._loop is None:
                return
            frame = indata.copy()
            self._loop.call_soon_threadsafe(self._offer_frame, frame)

        self._stream = sd.InputStream(
            samplerate=self.config.sample_rate,
            blocksize=self.config.frame_samples,
            channels=self.config.channels,
            dtype="float32",
            device=self.config.input_device or None,
            callback=callback,
        )
        self._stream.start()
        logger.info("Microphone stream started at %s Hz", self.config.sample_rate)

    def _offer_frame(self, frame: Any) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        self.queue.put_nowait(frame)

    async def frames(self) -> AsyncIterator[Any]:
        while not self._closed.is_set():
            yield await self.queue.get()

    async def read(self) -> Any:
        return await self.queue.get()

    def clear(self, max_items: int | None = None) -> int:
        drained = 0
        while not self.queue.empty() and (max_items is None or drained < max_items):
            try:
                self.queue.get_nowait()
                drained += 1
            except asyncio.QueueEmpty:
                break
        return drained

    async def stop(self) -> None:
        self._closed.set()
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        logger.info("Microphone stream stopped")

    async def __aenter__(self) -> "MicrophoneStream":
        await self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.stop()
