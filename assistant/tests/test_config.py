from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from assistant.config import load_config


class ConfigTests(unittest.TestCase):
    def test_defaults_load(self) -> None:
        config = load_config(Path(tempfile.gettempdir()) / "missing-vanta-config.toml")
        self.assertEqual(config.audio.sample_rate, 16000)
        self.assertEqual(config.provider.active, "auto")
        self.assertEqual(config.stt.model_size, "small")

    def test_environment_overrides(self) -> None:
        previous = os.environ.get("VANTA_PROVIDER")
        os.environ["VANTA_PROVIDER"] = "nim"
        try:
            config = load_config(Path(tempfile.gettempdir()) / "missing-vanta-config.toml")
            self.assertEqual(config.provider.active, "nim")
        finally:
            if previous is None:
                os.environ.pop("VANTA_PROVIDER", None)
            else:
                os.environ["VANTA_PROVIDER"] = previous


if __name__ == "__main__":
    unittest.main()
