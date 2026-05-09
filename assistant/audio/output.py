from __future__ import annotations

import asyncio
import math
import wave
from pathlib import Path
from typing import Any

from assistant.config import AudioConfig


async def play_tone(config: AudioConfig, frequency_hz: int, duration_ms: int, volume: float = 0.18) -> None:
    try:
        import numpy as np
        import sounddevice as sd
    except Exception:
        await _winsound_beep(frequency_hz, duration_ms)
        return

    sample_count = int(config.sample_rate * duration_ms / 1000)
    t = np.arange(sample_count, dtype=np.float32) / config.sample_rate
    wave_data = (np.sin(2 * math.pi * frequency_hz * t) * volume).astype("float32")
    try:
        await asyncio.to_thread(sd.play, wave_data, config.sample_rate, device=config.output_device or None)
        await asyncio.to_thread(sd.wait)
    except asyncio.CancelledError:
        sd.stop()
        raise


async def play_wav_file(path: str | Path, config: AudioConfig) -> None:
    wav_path = Path(path)
    try:
        import numpy as np
        import sounddevice as sd
    except Exception:
        await _winsound_file(wav_path)
        return

    with wave.open(str(wav_path), "rb") as wav:
        sample_rate = wav.getframerate()
        channels = wav.getnchannels()
        sample_width = wav.getsampwidth()
        raw = wav.readframes(wav.getnframes())

    dtype_by_width: dict[int, Any] = {1: np.uint8, 2: np.int16, 4: np.int32}
    dtype = dtype_by_width.get(sample_width)
    if dtype is None:
        raise RuntimeError(f"Unsupported WAV sample width: {sample_width}")

    audio = np.frombuffer(raw, dtype=dtype)
    if sample_width == 1:
        audio = (audio.astype("float32") - 128) / 128
    else:
        audio = audio.astype("float32") / float(2 ** (8 * sample_width - 1))
    if channels > 1:
        audio = audio.reshape(-1, channels)

    try:
        await asyncio.to_thread(sd.play, audio, sample_rate, device=config.output_device or None)
        await asyncio.to_thread(sd.wait)
    except asyncio.CancelledError:
        sd.stop()
        raise


async def _winsound_beep(frequency_hz: int, duration_ms: int) -> None:
    try:
        import winsound
    except Exception as exc:  # pragma: no cover - platform specific
        raise RuntimeError("No audio playback backend is available") from exc
    await asyncio.to_thread(winsound.Beep, frequency_hz, duration_ms)


async def _winsound_file(path: Path) -> None:
    try:
        import winsound
    except Exception as exc:  # pragma: no cover - platform specific
        raise RuntimeError("No audio playback backend is available") from exc
    await asyncio.to_thread(winsound.PlaySound, str(path), winsound.SND_FILENAME)
