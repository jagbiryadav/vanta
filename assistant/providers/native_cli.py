from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from assistant.config import ProviderConfig
from assistant.providers.gemini_cli import _windows_command
from assistant.providers.gemini_speech import GeminiSemanticSpeechParser, SpeechCategory, SpeechEvent, clean_pty_text
from assistant.providers.terminal_interaction import (
    InteractionMode,
    InteractionState,
    TerminalInteractionDetector,
    map_voice_to_terminal_action,
)
from assistant.utils.status import get_status

logger = logging.getLogger(__name__)


ANSI_RE = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
BRACKETED_PASTE_START = "\x1b[200~"
BRACKETED_PASTE_END = "\x1b[201~"
SUBMIT_DELAY_SECONDS = 0.08


class GeminiNativeBridge:
    """Voice-to-Gemini CLI bridge with optional persistent PTY session."""

    def __init__(self, config: ProviderConfig, tts: object | None = None) -> None:
        self.config = config
        self.tts = tts
        self._session: PersistentGeminiSession | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if not self.config.persistent_native_session:
            logger.debug("Native Gemini bridge configured for one-shot mode")
            return
        if self._session is None or not self._session.is_alive:
            self._session = PersistentGeminiSession(self.config, self.tts)
            await self._session.start()

    async def send_prompt(self, prompt: str) -> None:
        cleaned = prompt.strip()
        if not cleaned:
            return
        async with self._lock:
            if self.config.persistent_native_session:
                await self.start()
                assert self._session is not None
                if await self._session.handle_interaction_voice(cleaned):
                    return
                await self._session.send_prompt(cleaned)
                return

            _status("think", "[THINKING] Launching native Gemini CLI with transcript")
            code = await run_native_once(self.config, cleaned)
            _status("think", "[THINKING] Gemini CLI exited with code %s", code)

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    async def interrupt(self, feedback: str = "Stopped.") -> None:
        if self._session is not None:
            await self._session.interrupt(feedback=feedback)


class PersistentGeminiSession:
    def __init__(self, config: ProviderConfig, tts: object | None = None) -> None:
        self.config = config
        self.tts = tts
        self.pty = None
        self.reader_task: asyncio.Task[None] | None = None
        self.ready = asyncio.Event()
        self.output_queue: asyncio.Queue[SpeechEvent | None] = asyncio.Queue(maxsize=12)
        self.tts_task: asyncio.Task[None] | None = None
        self._current_speech_task: asyncio.Task[None] | None = None
        self._closed = asyncio.Event()
        self._last_prompt = ""
        self._last_write = 0.0
        self._awaiting_response = False
        self._saw_response_activity = False
        self._speech_parser = GeminiSemanticSpeechParser(
            speech_mode=getattr(config, "speech_mode", "response-only"),
            status_cooldown_seconds=getattr(config, "speech_status_cooldown_seconds", 4.0),
        )
        self._interaction_detector = TerminalInteractionDetector()
        self._interaction_state = InteractionState()
        self._last_narration_at: dict[str, float] = {}
        self._turn_narration_keys: set[str] = set()

    @property
    def is_alive(self) -> bool:
        return bool(self.pty is not None and self.pty.isalive())

    async def start(self) -> None:
        if self.is_alive:
            return
        try:
            import winpty
        except Exception as exc:
            raise RuntimeError("Persistent native Gemini session requires pywinpty on Windows") from exc

        command = _windows_command([self.config.gemini_command, *_with_forced_model(self.config.gemini_native_args)])
        _status("think", "[THINKING] Starting persistent Gemini CLI PTY: %s", _redact_command(command))
        self.pty = winpty.PtyProcess.spawn(
            command,
            cwd=_provider_cwd(self.config),
            dimensions=(self.config.pty_rows, self.config.pty_cols),
        )
        self._closed.clear()
        self.reader_task = asyncio.create_task(self._reader_loop())
        if self.tts is not None and hasattr(self.tts, "speak_stream"):
            self.tts_task = asyncio.create_task(self._tts_loop())
        await self._wait_ready()

    async def send_prompt(self, prompt: str) -> None:
        await self._wait_ready()
        if not self.is_alive:
            get_status().update("connecting_gemini")
            await self.start()
        self.ready.clear()
        self._last_prompt = prompt
        self._last_write = time.monotonic()
        self._awaiting_response = True
        self._saw_response_activity = False
        self._speech_parser.reset_turn()
        self._turn_narration_keys.clear()
        self._clear_pending_speech()
        _status("think", "[THINKING] Injecting prompt into persistent Gemini session")
        await self._paste_and_submit(prompt)
        await self._wait_ready()
        await self.wait_for_speech_idle()
        cooldown = getattr(self.config, "speech_audio_cooldown_seconds", 0.6)
        if cooldown > 0:
            await asyncio.sleep(cooldown)

    async def interrupt(self, feedback: str = "Stopped.") -> None:
        get_status().update("interrupting")
        self._awaiting_response = False
        self._saw_response_activity = False
        self._speech_parser.reset_turn()
        self._interaction_detector.reset()
        self._interaction_state = InteractionState()
        self._clear_pending_speech()
        await self._cancel_current_speech()
        if self.is_alive and self.pty is not None:
            try:
                await asyncio.to_thread(self.pty.write, "\x03")
            except Exception:
                logger.debug("Gemini PTY interrupt write failed", exc_info=True)
        self.ready.set()
        get_status().update("cancelled")
        if feedback and self.tts is not None:
            try:
                await self.tts.speak(feedback)
            except Exception:
                logger.debug("Interrupt feedback speech failed", exc_info=True)

    async def handle_interaction_voice(self, utterance: str) -> bool:
        state = self._interaction_state
        if not state.is_active:
            state = InteractionState(mode=InteractionMode.SLASH_COMMAND)
        action = map_voice_to_terminal_action(utterance, state)
        if not self._interaction_state.is_active and (action is None or not action.submit_as_text):
            return False
        if action is None:
            _status(
                "warning",
                "Gemini is waiting for %s; could not map voice command: %s",
                state.mode.value,
                utterance,
            )
            return True
        get_status().update("tools", "Sending selection")
        logger.debug("Terminal action: %s", action.description)
        self.ready.clear()
        self._interaction_detector.reset()
        self._interaction_state = InteractionState()
        self._turn_narration_keys.clear()
        await self._write_terminal_action(action.payload)
        await self._wait_ready()
        await self.wait_for_speech_idle()
        return True

    async def _paste_and_submit(self, prompt: str) -> None:
        assert self.pty is not None
        # Gemini CLI intentionally treats an Enter that arrives within 30 ms of
        # typed text as multiline input. Paste and submit separately so voice
        # injection behaves like a user pressing Enter after finishing a prompt.
        payload = BRACKETED_PASTE_START + _normalize_prompt(prompt) + BRACKETED_PASTE_END
        await asyncio.to_thread(self.pty.write, payload)
        await asyncio.sleep(SUBMIT_DELAY_SECONDS)
        await asyncio.to_thread(self.pty.write, "\r")

    async def _write_terminal_action(self, payload: str) -> None:
        assert self.pty is not None
        await asyncio.to_thread(self.pty.write, payload)

    async def close(self) -> None:
        self._closed.set()
        if self.pty is not None and self.pty.isalive():
            await asyncio.to_thread(self.pty.terminate)
            try:
                await asyncio.wait_for(asyncio.to_thread(self.pty.wait), timeout=3)
            except asyncio.TimeoutError:
                if self.pty.isalive():
                    await asyncio.to_thread(self.pty.kill)
        if self.reader_task is not None:
            self.reader_task.cancel()
            await asyncio.gather(self.reader_task, return_exceptions=True)
        if self.tts_task is not None:
            await self.output_queue.put(None)
            await asyncio.gather(self.tts_task, return_exceptions=True)

    async def _wait_ready(self) -> None:
        if not self.is_alive:
            return
        try:
            await asyncio.wait_for(self.ready.wait(), timeout=45)
        except asyncio.TimeoutError:
            logger.warning("Timed out waiting for Gemini CLI prompt readiness; injecting anyway")

    async def _reader_loop(self) -> None:
        assert self.pty is not None
        while not self._closed.is_set() and self.pty.isalive():
            try:
                data = await asyncio.to_thread(self.pty.read, 4096)
            except EOFError:
                break
            except Exception:
                logger.exception("Gemini PTY read failed")
                break
            if not data:
                await asyncio.sleep(0.01)
                continue
            self._write_terminal(data)
            self._update_tool_status(data)
            self._update_interaction_state(data)
            await self._tee_for_tts(data)
            self._update_ready(data)
        logger.warning("Gemini session ended; reconnecting on next prompt")
        self.ready.set()

    def _write_terminal(self, data: str) -> None:
        sys.stdout.buffer.write(data.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()

    def _update_ready(self, data: str) -> None:
        plain = clean_pty_text(data)
        if self._interaction_state.is_active:
            self._awaiting_response = False
            self._saw_response_activity = False
            self._speech_parser.reset_turn()
            self.ready.set()
            return
        if self._awaiting_response:
            if "\u2726" in plain or "\u00e2\u0153\u00a6" in plain:
                self._saw_response_activity = True
            if _is_gemini_busy(plain) or "✦" in plain:
                self._saw_response_activity = True
            if (
                self._saw_response_activity
                and not _is_gemini_busy(plain)
                and ("Type your message" in plain or re.search(r">\s*$", plain))
                and time.monotonic() - self._last_write > 0.5
            ):
                self._awaiting_response = False
                self._finalize_turn_speech()
                self.ready.set()
            return

        if "Type your message" in plain or re.search(r">\s*$", plain):
            self.ready.set()

    def _update_interaction_state(self, data: str) -> None:
        state = self._interaction_detector.feed(data)
        if state is None:
            self._interaction_state = self._interaction_detector.state
            return
        self._interaction_state = state
        logger.info("Terminal interaction detected: %s", state.mode.value)
        get_status().update(_approval_status_key(state), _approval_hint(state))
        self._clear_pending_speech()
        if state.narration and state.mode in {
            InteractionMode.PERMISSION_PROMPT,
            InteractionMode.MENU_SELECTION,
            InteractionMode.SHELL_CONFIRMATION,
            InteractionMode.SLASH_COMMAND,
        }:
            self._enqueue_speech(
                SpeechEvent(
                    category=SpeechCategory.TOOL_STATUS,
                    text=_approval_narration(state),
                    priority=20,
                    replace_pending=True,
                )
            )

    def _update_tool_status(self, data: str) -> None:
        if self._interaction_state.is_active:
            return
        semantic = _semantic_tool_status(clean_pty_text(data))
        if semantic is None:
            return
        state, message = semantic
        get_status().update(state, message)
        self._enqueue_narration(state)

    def _enqueue_narration(self, state: str) -> None:
        if not self._awaiting_response or self._interaction_state.is_active:
            return
        text = _semantic_narration(state, self._last_prompt)
        if not text:
            return
        now = time.monotonic()
        key = f"{state}:{text}"
        cooldown = 8.0 if state != "thinking" else 12.0
        if key in self._turn_narration_keys:
            return
        if now - self._last_narration_at.get(key, 0.0) < cooldown:
            return
        self._turn_narration_keys.add(key)
        self._last_narration_at[key] = now
        self._enqueue_speech(
            SpeechEvent(
                category=SpeechCategory.TOOL_STATUS,
                text=text,
                priority=2,
                replace_pending=False,
            )
        )

    async def _tee_for_tts(self, data: str) -> None:
        if self.tts is None or not self._awaiting_response:
            return
        for event in self._speech_parser.feed(data):
            if self._last_prompt and self._last_prompt[:30] in event.text:
                continue
            self._enqueue_speech(event)

    def _enqueue_speech(self, event: SpeechEvent) -> None:
        if event.replace_pending or event.category == SpeechCategory.ASSISTANT_RESPONSE:
            self._clear_pending_speech()
        try:
            self.output_queue.put_nowait(event)
        except asyncio.QueueFull:
            logger.debug("Dropping semantic TTS event because queue is full: %s", event.category)

    def _finalize_turn_speech(self) -> None:
        event = self._speech_parser.finalize_response()
        if event is not None:
            self._enqueue_speech(event)

    def _clear_pending_speech(self) -> None:
        while True:
            try:
                self.output_queue.get_nowait()
                self.output_queue.task_done()
            except asyncio.QueueEmpty:
                return

    async def wait_for_speech_idle(self) -> None:
        await self.output_queue.join()

    async def _tts_loop(self) -> None:
        try:
            while True:
                event = await self.output_queue.get()
                try:
                    if event is None:
                        return
                    try:
                        self._current_speech_task = asyncio.create_task(self.tts.speak(event.text))
                        await self._current_speech_task
                    except asyncio.CancelledError:
                        if self._closed.is_set():
                            raise
                        logger.debug("Current speech cancelled")
                    except Exception:
                        logger.exception("Native TTS event failed; dropping speech event")
                    finally:
                        self._current_speech_task = None
                finally:
                    self.output_queue.task_done()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Native TTS tee failed")

    async def _cancel_current_speech(self) -> None:
        task = self._current_speech_task
        if task is None or task.done():
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def _provider_cwd(config: ProviderConfig) -> str | None:
    if not config.gemini_cwd:
        return None
    path = Path(config.gemini_cwd)
    if not path.is_absolute():
        path = Path.cwd() / path
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


async def run_native_once(config: ProviderConfig, prompt: str) -> int:
    model = os.getenv("VANTA_GEMINI_MODEL", os.getenv("HERMES_GEMINI_MODEL", config.gemini_api_model or "gemini-3-flash-preview"))
    command = _windows_command([config.gemini_command, "-m", model, "-p", prompt])
    _status("think", "Gemini native command: %s", _redact_command(command))
    process = await asyncio.create_subprocess_exec(*command, stdout=None, stderr=None, cwd=_provider_cwd(config))
    code = await process.wait()
    if code != 0:
        logger.error("Gemini CLI failed with exit code %s", code)
    return code


async def run_native_interactive(config: ProviderConfig) -> int:
    command = _windows_command([config.gemini_command, *_with_forced_model(config.gemini_native_args)])
    _status("think", "[THINKING] Launching real native Gemini CLI: %s", _redact_command(command))
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=None,
        stdout=None,
        stderr=None,
        cwd=_provider_cwd(config),
    )
    return await process.wait()


def _redact_command(command: list[str]) -> str:
    return subprocess.list2cmdline(command)


def _normalize_prompt(prompt: str) -> str:
    return prompt.replace("\r\n", "\n").replace("\r", "\n").strip()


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


def _is_gemini_busy(text: str) -> bool:
    return any(marker in text for marker in ("Thinking...", "Generating", "esc to cancel"))


def _semantic_tool_status(text: str) -> tuple[str, str] | None:
    lowered = text.lower()
    if "googlesearch" in lowered or "searching the web" in lowered:
        return "search", ""
    if "readfile" in lowered or "reading" in lowered and "file" in lowered:
        return "read_files", ""
    if "writefile" in lowered or "writing to" in lowered or "apply this change" in lowered:
        return "write_files", ""
    if "run_shell_command" in lowered or re.search(r"\b(shell|powershell|cmd|bash)\b", lowered):
        return "shell", ""
    if "thinking" in lowered or "generating" in lowered or "responding" in lowered:
        return "thinking", ""
    return None


def _semantic_narration(state: str, prompt: str) -> str:
    focus = _prompt_focus(prompt)
    if state == "search":
        if focus:
            return f"I'm checking the latest information about {focus}."
        return "I'm checking the latest information online."
    if state == "read_files":
        if focus:
            return f"I'm looking through the project files for {focus}."
        return "I'm looking through the project files."
    if state == "write_files":
        return "I'm preparing the file changes."
    if state == "shell":
        return "I need to check that with a shell command."
    if state == "thinking":
        return "Let me think about that."
    return ""


def _approval_status_key(state: InteractionState) -> str:
    text = f"{state.narration} {state.raw_summary}".lower()
    if "shell" in text or "command" in text:
        return "approval_shell"
    if "file" in text or "write" in text or "change" in text:
        return "approval_file"
    return "approval"


def _approval_hint(state: InteractionState) -> str:
    labels = [option.label for option in state.options if option.label]
    useful = [label for label in labels if re.search(r"\b(allow|cancel|no|yes|session|once)\b", label, re.I)]
    if useful:
        return "Say: " + " / ".join(f'"{label}"' for label in useful[:3])
    if state.mode == InteractionMode.SHELL_CONFIRMATION:
        return 'Say: "Yes" / "No" / "Cancel"'
    return 'Say: "Allow once" / "Cancel"'


def _approval_narration(state: InteractionState) -> str:
    key = _approval_status_key(state)
    if key == "approval_shell":
        return "I need your permission before running this command."
    if key == "approval_file":
        return "I need your permission before changing files."
    return "I need your permission before continuing."


def _prompt_focus(prompt: str) -> str:
    text = prompt.lower().strip()
    text = re.sub(r"\b(please|can you|could you|tell me|show me|find|search|look up|latest|about|for)\b", " ", text)
    text = re.sub(r"[^a-z0-9\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 64:
        text = text[:64].rsplit(" ", 1)[0].strip()
    return text


def _plain_text(data: str) -> str:
    return ANSI_RE.sub("", data).replace("\r", "\n")


def _extract_speakable_text_legacy(data: str) -> str:
    text = _plain_text(data)
    text = re.sub(r"[╭╮╰╯│─▀▄▝▜▗▟⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏◇]", " ", text)
    text = re.sub(r"\b(Type your message|workspace|sandbox|quota|GEMINI.md|Signed in|Gemini CLI|Waiting for authentication)\b.*", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 8:
        return ""
    return text + " "


def _extract_speakable_text(data: str) -> str:
    text = _plain_text(data)
    if "✦" in text:
        text = text.rsplit("✦", 1)[-1]
    text = re.split(
        r"(?:Thinking\.{3}|Generating|Responding|esc to cancel|\? for shortcuts|Shift\+Tab|workspace|sandbox|quota|Type your message)",
        text,
        maxsplit=1,
    )[0]
    text = re.sub(r"[╭╮╰╯│─▀▄▝▜▗▟⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏◇]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 4 or not re.search(r"[A-Za-z0-9]", text):
        return ""
    return text + " "


def _status(method: str, message: str, *args: object) -> None:
    log_method = getattr(logger, method, None)
    if callable(log_method):
        log_method(message, *args)
    else:
        logger.info(message, *args)
