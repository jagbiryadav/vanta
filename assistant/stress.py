from __future__ import annotations

import asyncio
import json
import time
from dataclasses import asdict, dataclass

from assistant.providers.gemini_speech import GeminiSemanticSpeechParser
from assistant.providers.native_cli import _semantic_narration


@dataclass(slots=True)
class StressReport:
    iterations: int
    seconds: float
    parser_events: int
    narration_samples: int

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


async def run_stress(iterations: int = 1000) -> StressReport:
    started = time.perf_counter()
    parser = GeminiSemanticSpeechParser()
    parser_events = 0
    narration_samples = 0
    frames = [
        "Thinking... (esc to cancel)\n",
        "GoogleSearch Searching the web for: latest AI news\n",
        "\u2726 Here is a concise answer.\n",
        "Type your message\n>",
    ]
    for index in range(iterations):
        frame = frames[index % len(frames)]
        parser_events += len(parser.feed(frame))
        if index % 4 == 3 and parser.finalize_response() is not None:
            parser.reset_turn()
        if _semantic_narration("search", "latest AI news from India"):
            narration_samples += 1
        if index % 100 == 0:
            await asyncio.sleep(0)
    return StressReport(
        iterations=iterations,
        seconds=time.perf_counter() - started,
        parser_events=parser_events,
        narration_samples=narration_samples,
    )
