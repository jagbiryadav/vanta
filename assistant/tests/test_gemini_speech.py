from __future__ import annotations

import unittest

from assistant.providers.gemini_speech import GeminiSemanticSpeechParser, SpeechCategory


class GeminiSpeechParserTests(unittest.TestCase):
    def test_response_only_extracts_assistant_text(self) -> None:
        parser = GeminiSemanticSpeechParser()
        self.assertEqual(parser.feed("\x1b[38m\u2726 Python is useful.\x1b[0m"), [])
        event = parser.finalize_response()
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.category, SpeechCategory.ASSISTANT_RESPONSE)
        self.assertEqual(event.text, "Python is useful.")

    def test_terminal_chrome_is_not_spoken(self) -> None:
        parser = GeminiSemanticSpeechParser()
        frame = """
        Shift+Tab to accept edits
        > Type your message or @path/to/file
        workspace sandbox /model quota 5% used
        """
        self.assertEqual(parser.feed(frame), [])

    def test_redraws_are_deduplicated(self) -> None:
        parser = GeminiSemanticSpeechParser()
        frame = "\u2726 Same answer.\n\u2726 Same answer.\n"
        self.assertEqual(parser.feed(frame), [])
        event = parser.finalize_response()
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.text, "Same answer.")

    def test_response_only_suppresses_tool_and_thinking_status(self) -> None:
        parser = GeminiSemanticSpeechParser("response-only")
        frame = "Thinking... (esc to cancel)\nGoogleSearch Searching the web for Gemini CLI\n"
        self.assertEqual(parser.feed(frame), [])

    def test_concise_maps_tool_status(self) -> None:
        parser = GeminiSemanticSpeechParser("concise")
        events = parser.feed("GoogleSearch Searching the web for Gemini CLI\n")
        self.assertEqual([event.text for event in events], ["Searching the web..."])

    def test_code_blocks_are_suppressed(self) -> None:
        parser = GeminiSemanticSpeechParser()
        frame = "\u2726 Here is code:\n```python\ndef hello():\n    return 'hi'\n```\n"
        parser.feed(frame)
        event = parser.finalize_response()
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.text, "Here is code:")

    def test_text_before_assistant_marker_is_ignored(self) -> None:
        parser = GeminiSemanticSpeechParser()
        parser.feed("tools provided\nreal-time fraud detection\n")
        self.assertIsNone(parser.finalize_response())

    def test_gemini_title_prefix_is_removed_on_finalize(self) -> None:
        parser = GeminiSemanticSpeechParser()
        parser.feed("\u2726 Working\u2026 (gemini) final buffer ok.\n")
        event = parser.finalize_response()
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.text, "final buffer ok.")

    def test_numbered_code_lines_are_suppressed(self) -> None:
        parser = GeminiSemanticSpeechParser()
        parser.feed("\u2726 I created the page.\n68         }\n79 <input type=\"text\" required>\n")
        event = parser.finalize_response()
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.text, "I created the page.")


if __name__ == "__main__":
    unittest.main()
