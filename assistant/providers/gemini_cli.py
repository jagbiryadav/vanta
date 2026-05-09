from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
import time
import json
from pathlib import Path
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass

from assistant.config import ProviderConfig
from assistant.providers.base import AIProvider, ProviderMessage

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class GeminiCLIProfile:
    command: list[str]
    spawn_seconds: float | None = None
    first_stdout_seconds: float | None = None
    first_yield_seconds: float | None = None
    total_seconds: float | None = None
    stdout_chars: int = 0
    stderr_chars: int = 0
    return_code: int | None = None
    stderr_tail: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class GeminiCLIProvider(AIProvider):
    name = "gemini_cli"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.last_profile: GeminiCLIProfile | None = None

    async def stream_response(self, prompt: str, history: list[ProviderMessage] | None = None) -> AsyncIterator[str]:
        del history
        args = [_format_arg(arg, prompt) for arg in _with_forced_model(self.config.gemini_args)]
        command = _windows_command([self.config.gemini_command, *args])
        profile = GeminiCLIProfile(command=command)
        self.last_profile = profile
        started = time.perf_counter()

        logger.think("Running Gemini CLI")
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=_provider_cwd(self.config),
        )
        profile.spawn_seconds = time.perf_counter() - started
        assert process.stdout is not None
        assert process.stderr is not None

        stderr_task = asyncio.create_task(process.stderr.read())
        try:
            if _uses_stream_json(command):
                async for text in self._stream_json(process, profile, started):
                    yield text
            else:
                async for text in self._stream_text(process, profile, started):
                    yield text

            profile.return_code = await process.wait()
            profile.total_seconds = time.perf_counter() - started
            stderr = (await stderr_task).decode("utf-8", errors="replace")
            profile.stderr_chars = len(stderr)
            profile.stderr_tail = stderr[-600:]
            if profile.return_code != 0:
                raise RuntimeError(f"Gemini CLI failed with exit code {profile.return_code}: {stderr.strip()}")
            if stderr:
                logger.debug("Gemini CLI stderr: %s", stderr.strip())
        finally:
            if process.returncode is None:
                process.terminate()
            if not stderr_task.done():
                stderr_task.cancel()

    async def _stream_text(
        self,
        process: asyncio.subprocess.Process,
        profile: GeminiCLIProfile,
        started: float,
    ) -> AsyncIterator[str]:
        assert process.stdout is not None
        while True:
            chunk = await process.stdout.read(64)
            if not chunk:
                break
            now = time.perf_counter()
            if profile.first_stdout_seconds is None:
                profile.first_stdout_seconds = now - started
            if profile.first_yield_seconds is None:
                profile.first_yield_seconds = now - started
            text = chunk.decode("utf-8", errors="replace")
            profile.stdout_chars += len(text)
            print(text, end="", flush=True)
            yield text

    async def _stream_json(
        self,
        process: asyncio.subprocess.Process,
        profile: GeminiCLIProfile,
        started: float,
    ) -> AsyncIterator[str]:
        assert process.stdout is not None
        while True:
            raw_line = await process.stdout.readline()
            if not raw_line:
                break
            now = time.perf_counter()
            if profile.first_stdout_seconds is None:
                profile.first_stdout_seconds = now - started
            line = raw_line.decode("utf-8", errors="replace").strip()
            profile.stdout_chars += len(line)
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                logger.debug("Non-JSON Gemini CLI stdout: %s", line)
                continue
            if event.get("type") != "message" or event.get("role") != "assistant":
                continue
            text = str(event.get("content", ""))
            if not text:
                continue
            if profile.first_yield_seconds is None:
                profile.first_yield_seconds = time.perf_counter() - started
            print(text, end="", flush=True)
            yield text


async def profile_cli_once(config: ProviderConfig, prompt: str) -> GeminiCLIProfile:
    provider = GeminiCLIProvider(config)
    async for _ in provider.stream_response(prompt):
        pass
    if provider.last_profile is None:
        raise RuntimeError("Gemini CLI profile was not captured")
    return provider.last_profile


def _windows_command(command: list[str]) -> list[str]:
    if os.name != "nt":
        return command
    resolved = shutil.which(command[0])
    if not resolved:
        return command
    suffix = os.path.splitext(resolved)[1].lower()
    if suffix in {".ps1", ".cmd", ".bat"}:
        npm_bundle = _npm_gemini_bundle(resolved)
        if npm_bundle:
            return ["node", npm_bundle, *command[1:]]
    if suffix == ".ps1":
        return [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            resolved,
            *command[1:],
        ]
    if suffix in {".cmd", ".bat"}:
        quoted = subprocess.list2cmdline(["call", resolved, *command[1:]])
        return ["cmd.exe", "/d", "/s", "/c", quoted]
    return [resolved, *command[1:]]


def _format_arg(arg: str, prompt: str) -> str:
    return arg.format(prompt=prompt)


def _with_forced_model(args: list[str]) -> list[str]:
    model = os.getenv("VANTA_GEMINI_MODEL", os.getenv("HERMES_GEMINI_MODEL", "gemini-3-flash-preview"))
    updated = list(args)
    for index, arg in enumerate(updated):
        if arg in {"-m", "--model"} and index + 1 < len(updated):
            updated[index + 1] = model
            return updated
        if arg.startswith("--model="):
            updated[index] = f"--model={model}"
            return updated
    return ["-m", model, *updated]


def _npm_gemini_bundle(resolved: str) -> str | None:
    if not os.path.basename(resolved).lower().startswith("gemini."):
        return None
    root = os.path.dirname(resolved)
    bundle = os.path.join(root, "node_modules", "@google", "gemini-cli", "bundle", "gemini.js")
    return bundle if os.path.exists(bundle) else None


def _uses_stream_json(command: list[str]) -> bool:
    return "--output-format" in command and "stream-json" in command


def _provider_cwd(config: ProviderConfig) -> str | None:
    if not config.gemini_cwd:
        return None
    path = Path(config.gemini_cwd)
    if not path.is_absolute():
        path = Path.cwd() / path
    path.mkdir(parents=True, exist_ok=True)
    return str(path)
