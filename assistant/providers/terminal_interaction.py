from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from assistant.providers.gemini_speech import clean_pty_text, normalize_line


class InteractionMode(str, Enum):
    NORMAL_CONVERSATION = "normal_conversation"
    PERMISSION_PROMPT = "permission_prompt"
    MENU_SELECTION = "menu_selection"
    TEXT_INPUT = "text_input"
    SHELL_CONFIRMATION = "shell_confirmation"
    SLASH_COMMAND = "slash_command"


@dataclass(slots=True)
class InteractionOption:
    number: int
    label: str


@dataclass(slots=True)
class InteractionState:
    mode: InteractionMode = InteractionMode.NORMAL_CONVERSATION
    options: list[InteractionOption] = field(default_factory=list)
    narration: str = ""
    raw_summary: str = ""

    @property
    def is_active(self) -> bool:
        return self.mode != InteractionMode.NORMAL_CONVERSATION


@dataclass(slots=True)
class TerminalAction:
    payload: str
    description: str
    submit_as_text: bool = False


class TerminalInteractionDetector:
    def __init__(self) -> None:
        self.state = InteractionState()

    def reset(self) -> None:
        self.state = InteractionState()

    def feed(self, data: str) -> InteractionState | None:
        lines = [normalize_line(line) for line in clean_pty_text(data).splitlines()]
        lines = [line for line in lines if line]
        if not lines:
            return None
        text = "\n".join(lines[-40:])
        if _looks_ready_for_normal_input(text) and not _contains_explicit_interaction_prompt(text.lower()):
            if self.state.is_active:
                self.reset()
            return None
        detected = detect_interaction_state(text)
        if detected.is_active:
            if _state_signature(detected) != _state_signature(self.state):
                self.state = detected
                return detected
            self.state = detected
            return None
        if self.state.is_active and _looks_ready_for_normal_input(text):
            self.reset()
        return None


def detect_interaction_state(text: str) -> InteractionState:
    options = _extract_numbered_options(text)
    lower = text.lower()

    if _has_permission_prompt(lower, options):
        return InteractionState(
            mode=InteractionMode.PERMISSION_PROMPT,
            options=options,
            narration=_permission_narration(lower, options),
            raw_summary=_compact(text),
        )
    if _has_shell_confirmation(lower):
        return InteractionState(
            mode=InteractionMode.SHELL_CONFIRMATION,
            options=options,
            narration="Gemini is asking for confirmation before running a command.",
            raw_summary=_compact(text),
        )
    if options and re.search(r"\b(select|choose|option)\b", lower):
        return InteractionState(
            mode=InteractionMode.MENU_SELECTION,
            options=options,
            narration="Gemini is waiting for a menu selection.",
            raw_summary=_compact(text),
        )
    if re.search(r"\b(slash command|select a command|choose a command|available commands)\b", lower):
        return InteractionState(
            mode=InteractionMode.SLASH_COMMAND,
            options=options,
            narration="Gemini slash command UI is open.",
            raw_summary=_compact(text),
        )
    return InteractionState()


def map_voice_to_terminal_action(utterance: str, state: InteractionState) -> TerminalAction | None:
    text = _normalize_voice(utterance)
    if not text:
        return None

    slash = _slash_command(text)
    if slash:
        return TerminalAction(slash + "\r", f"slash command {slash}", submit_as_text=True)

    if _is_cancel(text):
        return TerminalAction("\x1b", "cancel")

    option = _match_option(text, state.options)
    if option is not None:
        return TerminalAction(f"{option.number}\r", f"select option {option.number}: {option.label}")

    if state.mode in {InteractionMode.PERMISSION_PROMPT, InteractionMode.SHELL_CONFIRMATION}:
        if re.search(r"\b(allow|approve|yes|yeah|yep|proceed|continue|confirm|okay|ok)\b", text):
            option = _preferred_allow_option(state.options)
            if option is not None:
                return TerminalAction(f"{option.number}\r", f"select option {option.number}: {option.label}")
            return TerminalAction("y\r", "confirm")
        if re.search(r"\b(no|deny|reject|do not|don't|stop)\b", text):
            option = _preferred_deny_option(state.options)
            if option is not None:
                return TerminalAction(f"{option.number}\r", f"select option {option.number}: {option.label}")
            return TerminalAction("n\r", "deny")

    if state.mode == InteractionMode.MENU_SELECTION:
        ordinal = _spoken_ordinal(text)
        if ordinal is not None:
            option = next((item for item in state.options if item.number == ordinal), None)
            if option is not None:
                return TerminalAction(f"{option.number}\r", f"select option {option.number}: {option.label}")

    return None


def _has_permission_prompt(lower: str, options: list[InteractionOption]) -> bool:
    if any("allow" in option.label.lower() for option in options):
        return True
    return bool(re.search(r"\b(apply this change|permission|approve|approval|allow once|allow for this session)\b", lower))


def _has_shell_confirmation(lower: str) -> bool:
    return bool(
        re.search(
            r"\b(?:run|execute|allow|approve|confirm|proceed).{0,80}\b(?:shell|command|terminal|powershell|cmd|bash)\b",
            lower,
        )
        or re.search(
            r"\b(?:shell|command|terminal|powershell|cmd|bash).{0,80}\b(?:yes|no|confirm|proceed|allow|approve)\b",
            lower,
        )
    )


def _extract_numbered_options(text: str) -> list[InteractionOption]:
    options: dict[int, str] = {}
    for line in text.splitlines():
        for number, label in re.findall(r"(?:^|\s)([1-9])[\).]\s+([^0-9\n\r]{2,80}?)(?=\s+[1-9][\).]|\s*$)", line):
            cleaned = _clean_option_label(label)
            if cleaned:
                options[int(number)] = cleaned
    return [InteractionOption(number, label) for number, label in sorted(options.items())]


def _clean_option_label(label: str) -> str:
    label = re.sub(r"[●○◉]", "", label)
    label = re.sub(r"\s+", " ", label).strip(" -")
    return label


def _match_option(text: str, options: list[InteractionOption]) -> InteractionOption | None:
    number = _spoken_option_number(text)
    if number is not None:
        match = next((item for item in options if item.number == number), None)
        if match is not None:
            return match
    for option in options:
        label = _normalize_voice(option.label)
        if label and (label in text or text in label):
            return option
        if "session" in text and "session" in label:
            return option
        if "once" in text and "once" in label:
            return option
    return None


def _preferred_allow_option(options: list[InteractionOption]) -> InteractionOption | None:
    for keyword in ("session", "once", "allow", "yes"):
        match = next((item for item in options if keyword in item.label.lower()), None)
        if match is not None:
            return match
    return options[0] if options else None


def _preferred_deny_option(options: list[InteractionOption]) -> InteractionOption | None:
    for keyword in ("no", "cancel", "deny", "reject", "suggest"):
        match = next((item for item in options if keyword in item.label.lower()), None)
        if match is not None:
            return match
    return None


def _spoken_option_number(text: str) -> int | None:
    match = re.search(r"\b(?:option|number|select|choose|pick)?\s*(one|two|three|four|five|six|seven|eight|nine|[1-9])\b", text)
    if not match:
        return _spoken_ordinal(text)
    return _number_word(match.group(1))


def _spoken_ordinal(text: str) -> int | None:
    match = re.search(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)\b", text)
    if not match:
        return None
    return {
        "first": 1,
        "second": 2,
        "third": 3,
        "fourth": 4,
        "fifth": 5,
        "sixth": 6,
        "seventh": 7,
        "eighth": 8,
        "ninth": 9,
    }[match.group(1)]


def _number_word(value: str) -> int:
    if value.isdigit():
        return int(value)
    return {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
    }[value]


def _slash_command(text: str) -> str | None:
    commands = {
        "help": "/help",
        "model": "/model",
        "models": "/model",
        "tools": "/tools",
        "tool": "/tools",
        "clear": "/clear",
        "auth": "/auth",
        "memory": "/memory",
    }
    if match := re.search(r"\b(?:run|open|type|enter)?\s*slash\s+([a-z]+)\b", text):
        return commands.get(match.group(1), "/" + match.group(1))
    for phrase, command in {
        "switch model": "/model",
        "change model": "/model",
        "show tools": "/tools",
        "open tools": "/tools",
        "clear terminal": "/clear",
        "clear screen": "/clear",
        "show help": "/help",
        "open help": "/help",
    }.items():
        if phrase in text:
            return command
    return None


def _is_cancel(text: str) -> bool:
    return bool(re.search(r"\b(cancel|escape|dismiss|go back|stop this)\b", text))


def _permission_narration(lower: str, options: list[InteractionOption]) -> str:
    if "writefile" in lower or "writing to" in lower or "apply this change" in lower:
        return "Gemini wants permission to write or modify a file."
    if "shell" in lower or "run_shell_command" in lower:
        return "Gemini wants permission to run a shell command."
    if any("allow" in option.label.lower() for option in options):
        return "Gemini is waiting for permission."
    return "Gemini is waiting for your approval."


def _looks_ready_for_normal_input(text: str) -> bool:
    return bool(re.search(r"(Type your message|>\s*$)", text))


def _contains_explicit_interaction_prompt(lower: str) -> bool:
    return bool(
        re.search(
            r"\b(apply this change|allow once|allow for this session|permission|approve|approval|select option|choose option|yes\s*/\s*no)\b",
            lower,
        )
        or _has_shell_confirmation(lower)
    )


def _state_signature(state: InteractionState) -> tuple[str, tuple[tuple[int, str], ...]]:
    return (state.mode.value, tuple((item.number, item.label) for item in state.options))


def _normalize_voice(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s/]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _compact(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()[:500]
