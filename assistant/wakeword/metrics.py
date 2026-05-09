from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path


METRICS_PATH = Path("assistant/logs/wake_metrics.jsonl")


@dataclass(slots=True)
class WakeMetric:
    event: str
    timestamp: float
    name: str = ""
    score: float = 0.0
    latency_ms: float = 0.0


def record_wake_metric(event: str, name: str = "", score: float = 0.0, latency_ms: float = 0.0) -> None:
    try:
        METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
        metric = WakeMetric(event=event, timestamp=time.time(), name=name, score=score, latency_ms=latency_ms)
        with METRICS_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(metric), separators=(",", ":")) + "\n")
    except Exception:
        return


def summarize_wake_metrics(limit: int = 500) -> dict[str, float | int]:
    if not METRICS_PATH.exists():
        return {"events": 0, "triggers": 0, "cooldown_suppressed": 0, "avg_trigger_latency_ms": 0.0}
    lines = METRICS_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    triggers = [event for event in events if event.get("event") == "trigger"]
    cooldown = [event for event in events if event.get("event") == "cooldown_suppressed"]
    avg_latency = 0.0
    if triggers:
        avg_latency = sum(float(event.get("latency_ms") or 0.0) for event in triggers) / len(triggers)
    return {
        "events": len(events),
        "triggers": len(triggers),
        "cooldown_suppressed": len(cooldown),
        "avg_trigger_latency_ms": round(avg_latency, 1),
    }
