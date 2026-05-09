from __future__ import annotations

import unittest

from assistant.interrupt import is_stop_phrase


class InterruptPhraseTests(unittest.TestCase):
    def test_detects_natural_stop_phrases(self) -> None:
        self.assertTrue(is_stop_phrase("hold on, stop talking"))
        self.assertTrue(is_stop_phrase("never mind"))
        self.assertTrue(is_stop_phrase("that's enough"))
        self.assertTrue(is_stop_phrase("enough"))

    def test_ignores_normal_prompt(self) -> None:
        self.assertFalse(is_stop_phrase("tell me about the login page"))


if __name__ == "__main__":
    unittest.main()
