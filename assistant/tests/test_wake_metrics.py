from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant.wakeword import metrics


class WakeMetricsTests(unittest.TestCase):
    def test_summarizes_wake_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wake_metrics.jsonl"
            with patch.object(metrics, "METRICS_PATH", path):
                metrics.record_wake_metric("trigger", "vanta", 0.7, 120.0)
                metrics.record_wake_metric("cooldown_suppressed")
                summary = metrics.summarize_wake_metrics()
        self.assertEqual(summary["events"], 2)
        self.assertEqual(summary["triggers"], 1)
        self.assertEqual(summary["cooldown_suppressed"], 1)
        self.assertEqual(summary["avg_trigger_latency_ms"], 120.0)


if __name__ == "__main__":
    unittest.main()
