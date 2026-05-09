from __future__ import annotations

import asyncio
import logging
import re
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

from assistant.config import AudioConfig, TTSConfig
from assistant.tts.player import AudioPlayer

logger = logging.getLogger(__name__)


class PiperTTSEngine:
    def __init__(self, tts_config: TTSConfig, audio_config: AudioConfig) -> None:
        self.tts_config = tts_config
        self.player = AudioPlayer(audio_config)
        self._warmed = False

    async def warmup(self) -> None:
        if self._warmed or not self.tts_config.warmup_text:
            return
        wav_path = await self.synthesize_to_file(self.tts_config.warmup_text)
        Path(wav_path).unlink(missing_ok=True)
        self._warmed = True

    async def speak(self, text: str) -> None:
        cleaned = sanitize_tts_text(text)
        if not cleaned:
            return
        wav_path = await self.synthesize_to_file(cleaned)
        try:
            await self.player.play_wav(wav_path)
        finally:
            Path(wav_path).unlink(missing_ok=True)

    async def speak_stream(self, chunks: AsyncIterator[str]) -> str:
        """Consume AI chunks continuously while speaking completed text chunks."""
        full_text: list[str] = []
        speech_queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=8)
        speaker = asyncio.create_task(self._speaker_worker(speech_queue))
        chunker = IncrementalTextChunker(
            min_chars=self.tts_config.min_chunk_chars,
            max_chars=self.tts_config.max_chunk_chars,
        )

        try:
            async for chunk in chunks:
                full_text.append(chunk)
                if not self.tts_config.sentence_streaming:
                    continue
                for ready in chunker.accept(chunk):
                    await speech_queue.put(ready)

            final = chunker.flush()
            if final:
                await speech_queue.put(final)
            elif not self.tts_config.sentence_streaming:
                text = "".join(full_text).strip()
                if text:
                    await speech_queue.put(text)
            await speech_queue.put(None)
            await speaker
            return "".join(full_text).strip()
        except asyncio.CancelledError:
            speaker.cancel()
            raise
        finally:
            if not speaker.done():
                speaker.cancel()

    async def _speaker_worker(self, queue: asyncio.Queue[str | None]) -> None:
        while True:
            text = await queue.get()
            if text is None:
                return
            await self.speak(text)

    async def synthesize_to_file(self, text: str) -> Path:
        if not self.tts_config.piper_model:
            raise RuntimeError("Piper model path is required for TTS")

        output = Path(tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name)
        command = [
            self.tts_config.piper_command,
            "--model",
            self.tts_config.piper_model,
            "--output_file",
            str(output),
        ]
        if self.tts_config.piper_config:
            command.extend(["--config", self.tts_config.piper_config])

        logger.speak("Synthesizing speech")
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await process.communicate(input=sanitize_tts_text(text).encode("utf-8", errors="ignore"))
        except asyncio.CancelledError:
            if process.returncode is None:
                process.kill()
            output.unlink(missing_ok=True)
            raise
        if process.returncode != 0:
            output.unlink(missing_ok=True)
            details = stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Piper failed with exit code {process.returncode}: {details}")
        if stdout:
            logger.debug("Piper stdout: %s", stdout.decode("utf-8", errors="replace").strip())
        return output


class TextOnlyTTS:
    async def warmup(self) -> None:
        return None

    async def speak(self, text: str) -> None:
        logger.speak("TTS disabled: %s", sanitize_tts_text(text))

    async def speak_stream(self, chunks: AsyncIterator[str]) -> str:
        full_text: list[str] = []
        async for chunk in chunks:
            full_text.append(chunk)
        return "".join(full_text).strip()


class IncrementalTextChunker:
    def __init__(self, min_chars: int, max_chars: int) -> None:
        self.min_chars = min_chars
        self.max_chars = max_chars
        self.buffer = ""

    def accept(self, text: str) -> list[str]:
        self.buffer += text
        ready: list[str] = []
        while True:
            chunk, rest = self._split_once(self.buffer)
            if not chunk:
                break
            ready.append(chunk.strip())
            self.buffer = rest.lstrip()
        return ready

    def flush(self) -> str:
        remaining = self.buffer.strip()
        self.buffer = ""
        return remaining

    def _split_once(self, text: str) -> tuple[str, str]:
        stripped = text.strip()
        if len(stripped) < self.min_chars:
            return "", text

        punctuation = re.search(r"^(.{1,%d}?[.!?।])(\s+|$)(.*)$" % self.max_chars, text, flags=re.DOTALL)
        if punctuation:
            return punctuation.group(1), punctuation.group(3)

        if len(stripped) >= self.max_chars:
            split_at = text.rfind(" ", 0, self.max_chars)
            if split_at < self.min_chars:
                split_at = self.max_chars
            return text[:split_at], text[split_at:]
        return "", text


def create_tts_engine(tts_config: TTSConfig, audio_config: AudioConfig) -> PiperTTSEngine | TextOnlyTTS:
    if not tts_config.enabled:
        return TextOnlyTTS()
    if tts_config.engine != "piper":
        raise ValueError(f"Unsupported TTS engine: {tts_config.engine}")
    return PiperTTSEngine(tts_config, audio_config)


def sanitize_tts_text(text: str, max_chars: int = 900) -> str:
    text = text.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")
    text = re.sub(r"[\ud800-\udfff]", "", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = re.sub(r"^[\s>✦•\-*]+", "", text)
    text = re.sub(r"\bupdate_topic\s*\(.*", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"\b(?:WriteFile|ReadFile|GoogleSearch|Apply this change|Allow once|Allow for this session)\b.*", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        truncated = text[:max_chars].rsplit(" ", 1)[0].strip()
        text = truncated or text[:max_chars].strip()
    return text


def _is_sentence_ready(text: str) -> bool:
    return bool(re.search(r"[.!?।]\s*$", text))


def _split_ready_sentence(text: str) -> tuple[str, str]:
    match = re.search(r"^(.+?[.!?।])(\s+.*)?$", text, flags=re.DOTALL)
    if match is None:
        return "", text
    ready = match.group(1)
    rest = match.group(2) or ""
    return ready, rest.lstrip()
