from __future__ import annotations

import os
import shutil
import sys
import threading
import time


class TerminalStatus:
    """Small non-scrolling status footer for Vanta state updates."""

    LABELS = {
        "idle": "ready",
        "starting": "starting gemini",
        "initializing_audio": "initializing audio",
        "loading_speech": "loading speech engine",
        "connecting_gemini": "connecting gemini",
        "wake": "ready",
        "listen": "listening",
        "recording": "recording",
        "speech_detected": "speech detected",
        "transcribing": "transcribing",
        "think": "thinking",
        "thinking": "thinking",
        "search": "searching web",
        "tools": "using tools",
        "read_files": "reading files",
        "write_files": "file changes",
        "shell": "shell command",
        "approval": "approval required",
        "approval_shell": "shell approval required",
        "approval_file": "file approval required",
        "interrupting": "interrupting",
        "cancelled": "cancelled",
        "speak": "speaking",
        "speaking": "speaking",
        "error": "error",
        "warning": "warning",
    }
    MIN_REPAINT_SECONDS = 0.25

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._text = ""
        self._last_rendered = ""
        self._last_render_at = 0.0
        self._dirty = False
        self._enabled = os.getenv("VANTA_STATUS_OVERLAY", os.getenv("HERMES_STATUS_OVERLAY", "1")) != "0"

    def update(self, state: str, message: str = "") -> None:
        label = self.LABELS.get(state.lower(), state.lower().replace("_", " "))
        text = _format_footer(label, _clean_message(message))
        with self._lock:
            if self._text == text:
                return
            self._text = text
            self._dirty = True
            self._render_locked(force=True)

    def hint(self, message: str) -> None:
        text = _format_footer("ready", _clean_message(message))
        with self._lock:
            if self._text == text:
                return
            self._text = text
            self._dirty = True
            self._render_locked(force=True)

    def clear(self) -> None:
        with self._lock:
            self._text = ""
            self._dirty = True
            self._render_locked(force=True)

    def render(self, force: bool = False) -> None:
        with self._lock:
            self._render_locked(force=force)

    def _render_locked(self, force: bool = False) -> None:
        if not self._enabled:
            return

        now = time.monotonic()
        if not force and not self._dirty and now - self._last_render_at < self.MIN_REPAINT_SECONDS:
            return
        if not force and not self._dirty and self._text == self._last_rendered:
            return

        columns, rows = shutil.get_terminal_size((120, 30))
        max_width = max(10, columns - 2)
        text = self._text[:max_width]
        if len(self._text) > max_width:
            text = self._text[: max(0, max_width - 3)].rstrip() + "..."

        stream = sys.stdout
        try:
            payload = f"\x1b[s\x1b[{rows};1H\x1b[2K\x1b[2m{text}\x1b[0m\x1b[u"
            encoding = getattr(stream, "encoding", None) or "utf-8"
            if hasattr(stream, "buffer"):
                stream.buffer.write(payload.encode(encoding, errors="replace"))
                stream.buffer.flush()
            else:
                stream.write(payload.encode(encoding, errors="replace").decode(encoding, errors="replace"))
                stream.flush()
            self._last_rendered = self._text
            self._last_render_at = now
            self._dirty = False
        except Exception:
            return


def get_status() -> TerminalStatus:
    global _STATUS
    try:
        return _STATUS
    except NameError:
        _STATUS = TerminalStatus()
        return _STATUS


def _clean_message(message: str) -> str:
    replacements = {
        "[LISTENING]": "listening",
        "[TRANSCRIBING]": "transcribing",
        "[THINKING]": "thinking",
        "[SPEAKING]": "speaking",
        "[PUSH-TO-TALK]": "",
    }
    text = str(message)
    for old, new in replacements.items():
        text = text.replace(old, new)
    return " ".join(text.split()).strip()


def _format_footer(label: str, body: str = "") -> str:
    label = label.strip().lower()
    body = body.strip()
    if body and body.lower() != label:
        return f"[{label}] {body}"
    return f"[{label}]"
