from __future__ import annotations

import unittest

from assistant.tts.engine import sanitize_tts_text


class TTSSanitizerTests(unittest.TestCase):
    def test_drops_surrogates_and_internal_gemini_metadata(self) -> None:
        text = '✦ Hello there. update_topic(title="x", summary="internal") \udc8f'
        self.assertEqual(sanitize_tts_text(text), "Hello there.")

    def test_drops_tool_approval_ui(self) -> None:
        text = "WriteFile Writing to index.html Apply this change? Allow once"
        self.assertEqual(sanitize_tts_text(text), "")


if __name__ == "__main__":
    unittest.main()
