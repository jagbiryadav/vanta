from __future__ import annotations

import unittest

from assistant.providers.native_cli import _approval_narration, _semantic_narration
from assistant.providers.terminal_interaction import InteractionMode, InteractionState


class NativeNarrationTests(unittest.TestCase):
    def test_search_narration_uses_prompt_context(self) -> None:
        text = _semantic_narration("search", "5 latest AI news from India")
        self.assertEqual(text, "I'm checking the latest information about 5 ai news from india.")

    def test_shell_narration_avoids_raw_command_language(self) -> None:
        text = _semantic_narration("shell", "open the login page")
        self.assertEqual(text, "I need to check that with a shell command.")

    def test_file_approval_narration_is_human(self) -> None:
        state = InteractionState(
            mode=InteractionMode.PERMISSION_PROMPT,
            narration="Gemini wants permission to write or modify a file.",
            raw_summary="WriteFile Apply this change",
        )
        self.assertEqual(_approval_narration(state), "I need your permission before changing files.")


if __name__ == "__main__":
    unittest.main()
