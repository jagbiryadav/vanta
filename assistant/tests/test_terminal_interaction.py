from __future__ import annotations

import unittest

from assistant.providers.terminal_interaction import (
    InteractionMode,
    TerminalInteractionDetector,
    detect_interaction_state,
    map_voice_to_terminal_action,
)


class TerminalInteractionTests(unittest.TestCase):
    def test_detects_gemini_write_permission_menu(self) -> None:
        state = detect_interaction_state(
            """
            ? WriteFile Writing to index.html
            Apply this change?
            1. Allow once
            2. Allow for this session
            3. Modify with external editor
            4. No, suggest changes (esc)
            """
        )
        self.assertEqual(state.mode, InteractionMode.PERMISSION_PROMPT)
        self.assertEqual([option.label for option in state.options[:2]], ["Allow once", "Allow for this session"])
        self.assertIn("write", state.narration.lower())

    def test_maps_allow_once_to_first_option(self) -> None:
        state = detect_interaction_state("1. Allow once 2. Allow for this session 3. Cancel")
        action = map_voice_to_terminal_action("allow once", state)
        self.assertIsNotNone(action)
        assert action is not None
        self.assertEqual(action.payload, "1\r")

    def test_maps_allow_for_session_to_second_option(self) -> None:
        state = detect_interaction_state("1. Allow once 2. Allow for this session 3. Cancel")
        action = map_voice_to_terminal_action("allow for this session", state)
        self.assertIsNotNone(action)
        assert action is not None
        self.assertEqual(action.payload, "2\r")

    def test_maps_cancel_to_escape(self) -> None:
        state = detect_interaction_state("1. Allow once 2. Allow for this session 3. Cancel")
        action = map_voice_to_terminal_action("cancel", state)
        self.assertIsNotNone(action)
        assert action is not None
        self.assertEqual(action.payload, "\x1b")

    def test_maps_slash_help(self) -> None:
        action = map_voice_to_terminal_action("open slash help", detect_interaction_state(""))
        self.assertIsNotNone(action)
        assert action is not None
        self.assertEqual(action.payload, "/help\r")

    def test_normal_gemini_footer_is_not_slash_prompt(self) -> None:
        state = detect_interaction_state("sandbox /model quota 3% used")
        self.assertEqual(state.mode, InteractionMode.NORMAL_CONVERSATION)

    def test_startup_idle_prompt_is_not_shell_confirmation(self) -> None:
        detector = TerminalInteractionDetector()
        state = detector.feed(
            """
            Shift+Tab to accept edits
            > sandbox /model quota
            no sandbox gemini-3-flash-preview 9% used
            """
        )
        self.assertIsNone(state)
        self.assertEqual(detector.state.mode, InteractionMode.NORMAL_CONVERSATION)

    def test_shell_confirmation_requires_explicit_confirm_language(self) -> None:
        state = detect_interaction_state("no sandbox /model quota command shortcuts")
        self.assertEqual(state.mode, InteractionMode.NORMAL_CONVERSATION)


if __name__ == "__main__":
    unittest.main()
