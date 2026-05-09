from __future__ import annotations

import unittest

from assistant.tts.engine import IncrementalTextChunker, _is_sentence_ready, _split_ready_sentence


class TTSChunkingTests(unittest.TestCase):
    def test_sentence_ready_accepts_punctuation_without_trailing_space(self) -> None:
        self.assertTrue(_is_sentence_ready("Hello."))
        self.assertTrue(_is_sentence_ready("Hello. "))

    def test_split_ready_sentence(self) -> None:
        ready, rest = _split_ready_sentence("Hello there. Next")
        self.assertEqual(ready, "Hello there.")
        self.assertEqual(rest, "Next")

    def test_incremental_chunker_splits_on_punctuation(self) -> None:
        chunker = IncrementalTextChunker(min_chars=8, max_chars=80)
        self.assertEqual(chunker.accept("Hello there."), ["Hello there."])

    def test_incremental_chunker_splits_long_text(self) -> None:
        chunker = IncrementalTextChunker(min_chars=8, max_chars=16)
        self.assertEqual(chunker.accept("This is a long chunk without punctuation"), ["This is a long", "chunk without"])


if __name__ == "__main__":
    unittest.main()
