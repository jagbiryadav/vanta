from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from enum import Enum


ANSI_RE = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
ASSISTANT_MARKERS = ("\u2726", "\u00e2\u0153\u00a6", "\u0432\u045a\u00a6")


class SpeechCategory(str, Enum):
    ASSISTANT_RESPONSE = "assistant_response"
    THINKING_STATUS = "thinking_status"
    TOOL_STATUS = "tool_status"
    TERMINAL_CHROME = "terminal_chrome"
    REDRAW_NOISE = "redraw_noise"
    CODE_BLOCK = "code_block"
    MARKDOWN_UI = "markdown_ui"
    QUOTA_STATUS = "quota/status"
    SYSTEM_NOISE = "system_noise"


@dataclass(slots=True)
class SpeechEvent:
    category: SpeechCategory
    text: str
    priority: int = 0
    replace_pending: bool = False


class GeminiSemanticSpeechParser:
    """Convert native Gemini PTY frames into speech-safe semantic events."""

    def __init__(self, speech_mode: str = "response-only", status_cooldown_seconds: float = 4.0) -> None:
        self.speech_mode = speech_mode
        self.status_cooldown_seconds = status_cooldown_seconds
        self._seen_response_hashes: set[str] = set()
        self._seen_status_hashes: set[str] = set()
        self._last_status_at: dict[str, float] = {}
        self._in_code_block = False
        self._assistant_started = False
        self._response_lines: list[str] = []
        self._response_line_hashes: set[str] = set()

    def reset_turn(self) -> None:
        self._seen_response_hashes.clear()
        self._seen_status_hashes.clear()
        self._last_status_at.clear()
        self._in_code_block = False
        self._assistant_started = False
        self._response_lines.clear()
        self._response_line_hashes.clear()

    def feed(self, data: str) -> list[SpeechEvent]:
        text = clean_pty_text(data)
        events: list[SpeechEvent] = []
        for raw_line in text.splitlines():
            line = normalize_line(raw_line)
            if not line:
                continue

            category = self.classify(line)
            if category == SpeechCategory.CODE_BLOCK:
                continue
            if category == SpeechCategory.ASSISTANT_RESPONSE:
                self._buffer_assistant_line(line)
                continue
            if category in {SpeechCategory.THINKING_STATUS, SpeechCategory.TOOL_STATUS}:
                event = self._status_event(line, category)
                if event is not None:
                    events.append(event)

        return events

    def finalize_response(self) -> SpeechEvent | None:
        text = clean_response_text("\n".join(self._response_lines))
        self._response_lines.clear()
        self._response_line_hashes.clear()
        self._assistant_started = False
        if not text or not is_speakable_response(text):
            return None
        digest = digest_text(text)
        if digest in self._seen_response_hashes:
            return None
        self._seen_response_hashes.add(digest)
        return SpeechEvent(
            category=SpeechCategory.ASSISTANT_RESPONSE,
            text=text,
            priority=10,
            replace_pending=True,
        )

    def classify(self, line: str) -> SpeechCategory:
        if self._is_code_boundary(line):
            self._in_code_block = not self._in_code_block
            return SpeechCategory.CODE_BLOCK
        if self._in_code_block or is_code_like(line):
            return SpeechCategory.CODE_BLOCK
        if is_tool_status(line):
            return SpeechCategory.TOOL_STATUS
        if is_quota_or_status(line):
            return SpeechCategory.QUOTA_STATUS
        if is_terminal_chrome(line):
            return SpeechCategory.TERMINAL_CHROME
        if is_markdown_ui(line):
            return SpeechCategory.MARKDOWN_UI
        if is_thinking_status(line):
            return SpeechCategory.THINKING_STATUS
        if is_redraw_noise(line):
            return SpeechCategory.REDRAW_NOISE
        if has_assistant_marker(line):
            return SpeechCategory.ASSISTANT_RESPONSE
        if self._assistant_started and extract_assistant_text(line):
            return SpeechCategory.ASSISTANT_RESPONSE
        return SpeechCategory.SYSTEM_NOISE

    def _buffer_assistant_line(self, line: str) -> None:
        if has_assistant_marker(line):
            self._assistant_started = True
        text = extract_assistant_text(line)
        if not text or not is_speakable_response(text):
            return
        self._merge_response_line(text)

    def _merge_response_line(self, text: str) -> None:
        digest = digest_text(text)
        if digest in self._response_line_hashes:
            return
        for index, existing in enumerate(self._response_lines):
            if text.startswith(existing) and len(text) > len(existing):
                old_digest = digest_text(existing)
                self._response_line_hashes.discard(old_digest)
                self._response_lines[index] = text
                self._response_line_hashes.add(digest)
                return
            if existing.startswith(text):
                return
        self._response_lines.append(text)
        self._response_line_hashes.add(digest)

    def _status_event(self, line: str, category: SpeechCategory) -> SpeechEvent | None:
        if self.speech_mode == "response-only":
            return None
        text = map_status_to_narration(line, verbose=self.speech_mode == "verbose")
        if not text:
            return None
        digest = digest_text(text)
        now = time.monotonic()
        if digest in self._seen_status_hashes:
            return None
        last = self._last_status_at.get(text, 0.0)
        if now - last < self.status_cooldown_seconds:
            return None
        self._seen_status_hashes.add(digest)
        self._last_status_at[text] = now
        return SpeechEvent(category=category, text=text, priority=1)

    def _is_code_boundary(self, line: str) -> bool:
        return line.strip().startswith("```")


def clean_pty_text(data: str) -> str:
    text = ANSI_RE.sub("", data)
    text = text.replace("\r", "\n")
    text = CONTROL_RE.sub("", text)
    return text


def normalize_line(line: str) -> str:
    for marker in ASSISTANT_MARKERS:
        line = line.replace(marker, " \u2726 ")
    line = re.sub(r"[\u2500-\u257f\u2580-\u259f\u2800-\u28ff]", " ", line)
    line = re.sub(r"\s+", " ", line)
    return line.strip()


def extract_assistant_text(line: str) -> str:
    for marker in ASSISTANT_MARKERS:
        if marker in line:
            line = line.rsplit(marker, 1)[-1]
            break
    if re.search(r"\b(Type your message|Shift\+Tab|workspace|sandbox|quota|GEMINI\.md)\b", line, re.I):
        return ""
    line = re.split(
        r"(?:Thinking\.{3}|Generating|Responding|esc to cancel|\? for shortcuts)",
        line,
        maxsplit=1,
    )[0]
    line = re.sub(r"^\s*[>*$#]+\s*", "", line)
    line = re.sub(r"^\s*[-*]\s+", "", line)
    return line.strip()


def has_assistant_marker(line: str) -> bool:
    return any(marker in line for marker in ASSISTANT_MARKERS)


def clean_response_text(text: str) -> str:
    lines: list[str] = []
    in_code = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if is_terminal_chrome(line) or is_quota_or_status(line) or is_tool_status(line):
            continue
        if is_code_like(line) or is_markdown_ui(line):
            continue
        if is_internal_or_approval_line(line):
            continue
        line = re.sub(
            r"^(?:Ready|Working|Thinking|Responding|Generating)[\s.\u2026-]*(?:\([^)]*gemini[^)]*\))?\s*",
            "",
            line,
            flags=re.I,
        )
        line = re.sub(r"^\s*[-*]\s+", "", line)
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return " ".join(lines).strip()


def is_speakable_response(text: str) -> bool:
    if len(text) < 2:
        return False
    if not re.search(r"[A-Za-z0-9]", text):
        return False
    if is_code_like(text) or is_terminal_chrome(text) or is_quota_or_status(text) or is_internal_or_approval_line(text):
        return False
    if re.search(r"\b(GoogleSearch|run_shell_command|Tool|stdout|stderr|Traceback|update_topic)\b", text):
        return False
    return True


def is_thinking_status(line: str) -> bool:
    return bool(re.search(r"\b(Thinking|Generating|Responding)\b|esc to cancel", line, re.I))


def is_tool_status(line: str) -> bool:
    return bool(
        re.search(
            r"\b(GoogleSearch|WebFetch|ReadFile|WriteFile|Shell|run_shell_command|Searching|Search|Apply this change|Allow once|Allow for this session|Modify with external editor|Writing to)\b",
            line,
            re.I,
        )
    )


def is_quota_or_status(line: str) -> bool:
    return bool(re.search(r"\b(quota|sandbox|workspace|model|GEMINI\.md|% used|no sandbox)\b", line, re.I))


def is_terminal_chrome(line: str) -> bool:
    return bool(
        re.search(
            r"\b(Type your message|Shift\+Tab|for shortcuts|Ready \(gemini\)|Gemini CLI|Signed in|Plan:|Waiting for authentication|/auth|/upgrade)\b",
            line,
            re.I,
        )
    )


def is_markdown_ui(line: str) -> bool:
    stripped = line.strip()
    if re.fullmatch(r"[-=_*`~]{3,}", stripped):
        return True
    return bool(re.fullmatch(r"[|+\-:\s]{6,}", stripped))


def is_redraw_noise(line: str) -> bool:
    if len(line) <= 1:
        return True
    return not bool(re.search(r"[A-Za-z0-9]", line))


def is_code_like(line: str) -> bool:
    return bool(
        re.search(
            r"^\s*(\d+\s+.*(?:[{};<>]|</?[A-Za-z])|def |class |import |from |return |if __name__|for |while |try:|except |Traceback|File \"|PS [A-Z]:|[A-Z]:\\|npm |pip |python |node |\$ |>>>|::|<[/A-Za-z!]|[.#]?[A-Za-z0-9_-]+\s*\{|[a-z-]+:\s*[^.?!]+;|}\s*$)",
            line,
        )
    )


def is_internal_or_approval_line(line: str) -> bool:
    return bool(
        re.search(
            r"\b(update_topic\s*\(|strategic_intent=|summary=|Apply this change|Allow once|Allow for this session|No, suggest changes|Ctrl\+O to show|first \d+ lines hidden)\b",
            line,
            re.I,
        )
    )


def map_status_to_narration(line: str, verbose: bool = False) -> str:
    if re.search(r"\b(GoogleSearch|Searching|Search)\b", line, re.I):
        return "Searching the web..."
    if re.search(r"\b(WebFetch|Fetching)\b", line, re.I):
        return "Reading the page..."
    if re.search(r"\b(ReadFile|WriteFile)\b", line, re.I):
        return "Working with files..." if verbose else ""
    if re.search(r"\b(Shell|run_shell_command)\b", line, re.I):
        return "Running a command..." if verbose else ""
    if re.search(r"\b(Thinking|Generating|Responding)\b|esc to cancel", line, re.I):
        return "Thinking..."
    return ""


def digest_text(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.blake2s(normalized.encode("utf-8"), digest_size=8).hexdigest()
