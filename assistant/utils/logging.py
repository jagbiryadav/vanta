from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from assistant.utils.status import get_status

try:
    from colorama import Fore, Style, init as colorama_init
except Exception:  # pragma: no cover - color is optional
    Fore = Style = None

    def colorama_init(*_: object, **__: object) -> None:
        return None


@dataclass(frozen=True)
class StatusColors:
    wake: str = ""
    listen: str = ""
    think: str = ""
    speak: str = ""
    error: str = ""
    reset: str = ""


def _colors() -> StatusColors:
    if Fore is None or Style is None:
        return StatusColors()
    return StatusColors(
        wake=Fore.CYAN,
        listen=Fore.GREEN,
        think=Fore.YELLOW,
        speak=Fore.MAGENTA,
        error=Fore.RED,
        reset=Style.RESET_ALL,
    )


class VantaFormatter(logging.Formatter):
    COLORS = {
        "WAKE": "wake",
        "LISTEN": "listen",
        "THINK": "think",
        "SPEAK": "speak",
        "ERROR": "error",
    }

    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
        self.colors = _colors()

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        key = self.COLORS.get(record.levelname)
        color = getattr(self.colors, key, "") if key else ""
        return f"{color}{rendered}{self.colors.reset}" if color else rendered


class VantaOverlayHandler(logging.Handler):
    STATUS_LEVELS = {
        "WAKE": "wake",
        "LISTEN": "listen",
        "THINK": "think",
        "SPEAK": "speak",
        "WARNING": "warning",
        "ERROR": "error",
        "CRITICAL": "error",
    }

    def emit(self, record: logging.LogRecord) -> None:
        state = self.STATUS_LEVELS.get(record.levelname)
        if state is None:
            return
        state, message = _semantic_status(state, record.getMessage())
        get_status().update(state, message)


def setup_logging(level: str = "INFO") -> None:
    colorama_init()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level.upper())

    log_dir = Path("assistant/logs")
    log_dir.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(log_dir / "vanta.log", encoding="utf-8")
    file_handler.setFormatter(VantaFormatter())
    root.addHandler(file_handler)

    root.addHandler(VantaOverlayHandler())

    if level.upper() == "DEBUG":
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(VantaFormatter())
        root.addHandler(handler)


def add_status_levels() -> None:
    levels = {"WAKE": 25, "LISTEN": 26, "THINK": 27, "SPEAK": 28}
    for name, value in levels.items():
        if logging.getLevelName(value) == f"Level {value}":
            logging.addLevelName(value, name)

    def log_for(level: int):
        def _log(self: logging.Logger, message: str, *args: object, **kwargs: object) -> None:
            if self.isEnabledFor(level):
                self._log(level, message, args, **kwargs)

        return _log

    for name, value in levels.items():
        setattr(logging.Logger, name.lower(), log_for(value))


def _semantic_status(state: str, message: str) -> tuple[str, str]:
    lowered = message.lower()
    if "starting persistent gemini" in lowered or "starting vanta" in lowered:
        return "starting", ""
    if "waiting for wake word" in lowered:
        return "idle", ""
    if "wake word detected" in lowered:
        return "recording", ""
    if "speech detected" in lowered:
        return "speech_detected", ""
    if "recording" in lowered or "speech detected" in lowered:
        return "recording", ""
    if "silence" in lowered and "ending capture" in lowered:
        return "transcribing", ""
    if "transcribing" in lowered or "processing audio" in lowered:
        return "transcribing", ""
    if "synthesizing speech" in lowered or "tts disabled" in lowered:
        return "speaking", ""
    if "searching the web" in lowered or "googlesearch" in lowered:
        return "search", ""
    if "readfile" in lowered:
        return "read_files", ""
    if "writefile" in lowered or "writing to" in lowered:
        return "write_files", ""
    if "shell" in lowered or "run_shell_command" in lowered:
        return "shell", ""
    if "thinking" in lowered or "injecting prompt" in lowered or "running gemini" in lowered:
        return "thinking", ""
    return state, message
