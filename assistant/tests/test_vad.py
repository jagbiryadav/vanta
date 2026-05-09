from __future__ import annotations

import unittest

import numpy as np

from assistant.config import AudioConfig, VADConfig
from assistant.stt.vad import EnergyVAD


class VADTests(unittest.TestCase):
    def test_detects_stop_after_silence(self) -> None:
        audio = AudioConfig(frame_ms=100)
        vad_config = VADConfig(energy_threshold=0.01, min_speech_ms=200, silence_stop_ms=300)
        vad = EnergyVAD(vad_config, audio)

        speech = np.ones((audio.frame_samples, 1), dtype=np.float32) * 0.03
        silence = np.zeros((audio.frame_samples, 1), dtype=np.float32)

        vad.accept(speech)
        vad.accept(speech)
        self.assertTrue(vad.state.started)

        vad.accept(silence)
        vad.accept(silence)
        self.assertFalse(vad.should_stop())
        vad.accept(silence)
        self.assertTrue(vad.should_stop())


if __name__ == "__main__":
    unittest.main()
