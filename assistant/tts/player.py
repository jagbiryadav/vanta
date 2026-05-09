from __future__ import annotations

from pathlib import Path

from assistant.audio.output import play_wav_file
from assistant.config import AudioConfig


class AudioPlayer:
    def __init__(self, config: AudioConfig) -> None:
        self.config = config

    async def play_wav(self, path: str | Path) -> None:
        await play_wav_file(path, self.config)
