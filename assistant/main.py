from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from enum import Enum
from pathlib import Path

from assistant.audio.devices import format_devices, list_devices
from assistant.audio.input import MicrophoneStream
from assistant.audio.output import play_tone
from assistant.benchmark import compare_gemini_providers, run_benchmarks, save_benchmark
from assistant.config import AppConfig, load_config, validate_runtime
from assistant.diagnostics import collect_diagnostics, save_report
from assistant.interrupt import InterruptionMonitor, is_stop_phrase
from assistant.providers.factory import create_provider
from assistant.providers.native_cli import GeminiNativeBridge, run_native_interactive
from assistant.stt.stream import SpeechRecorder
from assistant.stt.transcriber import FasterWhisperTranscriber
from assistant.stress import run_stress
from assistant.tts.engine import create_tts_engine
from assistant.utils.hotkey import wait_for_push_to_talk
from assistant.utils.logging import add_status_levels, setup_logging
from assistant.utils.status import get_status
from assistant.wakeword.engine import OpenWakeWordEngine
from assistant.wakeword.listener import WakeWordListener

add_status_levels()
logger = logging.getLogger(__name__)


class AudioState(str, Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"


class VantaAssistant:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.provider = create_provider(config)
        self.transcriber = FasterWhisperTranscriber(config.stt)
        self.recorder = SpeechRecorder(config.audio, config.vad)
        self.tts = create_tts_engine(config.tts, config.audio)
        self.native_bridge = GeminiNativeBridge(config.provider, self.tts)
        self.wake_engine = OpenWakeWordEngine(config.wakeword)
        self.listener = WakeWordListener(self.wake_engine)
        self.interrupt_monitor = InterruptionMonitor(config.audio, config.vad)
        self.audio_state = AudioState.IDLE

    def _set_audio_state(self, state: AudioState) -> None:
        if self.audio_state == state:
            return
        self.audio_state = state
        get_status().update(_state_key(state))
        logger.debug("Audio state -> %s", state.value)

    async def preload(self, native_mode: bool = True) -> None:
        get_status().update("initializing_audio")
        if self.config.stt.preload:
            get_status().update("loading_speech")
            await self.transcriber.load()
        if self.config.tts.warmup and not native_mode:
            await self.tts.warmup()
        if self.config.wakeword.enabled:
            await self.wake_engine.load()
        if native_mode and self.config.provider.native_bridge:
            get_status().update("connecting_gemini")
            await self.native_bridge.start()
            logger.info("Vanta Gemini bridge ready")
        get_status().update("idle")

    async def run_forever(self, push_to_talk: bool = False, native_mode: bool = True) -> None:
        await self.preload(native_mode=native_mode)
        async with MicrophoneStream(self.config.audio) as stream:
            while True:
                self._set_audio_state(AudioState.IDLE)
                await self._reset_turn_state(stream, "awaiting activation")
                if push_to_talk:
                    await wait_for_push_to_talk()
                elif self.config.wakeword.enabled:
                    await self.listener.wait_for_wake_word(stream)
                else:
                    await asyncio.to_thread(input, "Press Enter and speak...")

                self._set_audio_state(AudioState.LISTENING)
                logger.listen("[LISTENING]")
                await play_tone(
                    self.config.audio,
                    self.config.activation_tone_hz,
                    self.config.activation_tone_ms,
                )
                await self._handle_voice_turn(stream, native_mode=native_mode)
                await self._reset_turn_state(stream, "turn complete")

    async def run_text_turn(self, prompt: str, native_mode: bool = True) -> None:
        if native_mode and self.config.provider.native_bridge:
            await self.native_bridge.send_prompt(prompt)
            await self.native_bridge.close()
            return
        await self._speak_provider_response(prompt)

    async def _handle_voice_turn(self, stream: MicrophoneStream, native_mode: bool = True) -> None:
        logger.listen("[LISTENING] Recording")
        audio = await self.recorder.record_until_silence(stream)
        await play_tone(self.config.audio, max(220, self.config.activation_tone_hz // 2), 90)
        await self._drain_audio(stream, reason="post-record")
        self._set_audio_state(AudioState.TRANSCRIBING)
        logger.think("[TRANSCRIBING]")
        transcript = await self.transcriber.transcribe(audio)
        if not transcript.text:
            logger.info("No speech recognized")
            return

        logger.info("Voice prompt -> Gemini CLI: %s", transcript.text)
        if native_mode and self.config.provider.native_bridge:
            if is_stop_phrase(transcript.text):
                self._set_audio_state(AudioState.THINKING)
                await self.native_bridge.interrupt()
                self._set_audio_state(AudioState.IDLE)
                return
            self._set_audio_state(AudioState.THINKING)
            await self._drain_audio(stream, reason="pre-interrupt-monitor")
            interrupted = await self._run_native_turn_with_interrupts(stream, transcript.text)
            if interrupted:
                await self._handle_redirect_after_interrupt(stream)
            self._set_audio_state(AudioState.IDLE)
            await self._drain_audio(stream, reason="post-speech")
            return
        self._set_audio_state(AudioState.SPEAKING)
        await self._speak_provider_response(transcript.text, stream)

    async def _reset_turn_state(self, stream: MicrophoneStream, reason: str) -> None:
        self.recorder.vad.reset()
        self.wake_engine.reset()
        await self._drain_audio(stream, reason=reason)
        logger.debug("State reset: %s", reason)

    async def _drain_audio(self, stream: MicrophoneStream, reason: str) -> None:
        drained = stream.clear(max_items=64)
        if drained:
            logger.debug("Cleared %s buffered audio frames (%s)", drained, reason)

    async def _speak_provider_response(self, prompt: str, stream: MicrophoneStream | None = None) -> None:
        logger.think("[THINKING] Assistant wrapper mode")
        chunks = self.provider.stream_response(prompt)
        if stream is not None:
            await stream.stop()
            try:
                await self.tts.speak_stream(chunks)
            finally:
                await stream.start()
                await self._drain_audio(stream, reason="post-wrapper-tts")
                print()
            return
        try:
            await self.tts.speak_stream(chunks)
        finally:
            print()

    async def _run_native_turn_with_interrupts(self, stream: MicrophoneStream, prompt: str) -> bool:
        stop_monitor = asyncio.Event()
        gemini_task = asyncio.create_task(self.native_bridge.send_prompt(prompt))
        monitor_task = asyncio.create_task(self.interrupt_monitor.wait_for_user_speech(stream, stop_monitor))
        try:
            done, pending = await asyncio.wait(
                {gemini_task, monitor_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if monitor_task in done and not gemini_task.done():
                get_status().update("interrupting")
                gemini_task.cancel()
                await self.native_bridge.interrupt()
                await asyncio.gather(gemini_task, return_exceptions=True)
                return True
            if gemini_task in done:
                await gemini_task
                return False
        finally:
            stop_monitor.set()
            if not monitor_task.done():
                monitor_task.cancel()
            await asyncio.gather(monitor_task, return_exceptions=True)
        return False

    async def _handle_redirect_after_interrupt(self, stream: MicrophoneStream) -> None:
        self._set_audio_state(AudioState.LISTENING)
        await self._drain_audio(stream, reason="pre-redirect")
        try:
            audio = await asyncio.wait_for(self.recorder.record_until_silence(stream), timeout=8.0)
        except asyncio.TimeoutError:
            return
        self._set_audio_state(AudioState.TRANSCRIBING)
        transcript = await self.transcriber.transcribe(audio)
        if not transcript.text or is_stop_phrase(transcript.text):
            return
        self._set_audio_state(AudioState.THINKING)
        await self._drain_audio(stream, reason="pre-redirect-interrupt-monitor")
        await self._run_native_turn_with_interrupts(stream, transcript.text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Vanta Voice OS")
    parser.add_argument("--config", type=Path, help="Path to config.toml")
    parser.add_argument("--list-devices", action="store_true", help="List audio devices and exit")
    parser.add_argument("--text", help="Send one text prompt to Gemini and exit")
    parser.add_argument("--no-tts", action="store_true", help="Disable voice playback")
    parser.add_argument("--no-wake", action="store_true", help="Disable wake word and use Enter-to-record")
    parser.add_argument("--push-to-talk", action="store_true", help="Press Ctrl+Space or Enter to record")
    parser.add_argument("--chatbot-mode", action="store_true", help="Use Vanta provider/TTS wrapper instead of native Gemini CLI")
    parser.add_argument("--native-interactive", action="store_true", help="Launch untouched interactive Gemini CLI and exit")
    parser.add_argument(
        "--speech-mode",
        choices=("response-only", "concise", "verbose"),
        help="Native Gemini TTS mode: response-only, concise status, or verbose status/tool narration",
    )
    parser.add_argument("--vad-debug", action="store_true", help="Log live VAD levels and silence timer")
    parser.add_argument("--wake-debug", action="store_true", help="Log wake-word confidence scores")
    parser.add_argument("--diagnostics", action="store_true", help="Write diagnostics report and exit")
    parser.add_argument("--benchmark", action="store_true", help="Run provider/model benchmarks and exit")
    parser.add_argument("--fast-benchmark", action="store_true", help="Skip model loading during benchmark")
    parser.add_argument("--compare-providers", action="store_true", help="Benchmark Gemini CLI and Gemini API providers")
    parser.add_argument("--stress", type=int, metavar="N", help="Run lightweight long-session stress simulation")
    return parser


def _state_key(state: AudioState) -> str:
    return {
        AudioState.IDLE: "idle",
        AudioState.LISTENING: "listen",
        AudioState.TRANSCRIBING: "transcribing",
        AudioState.THINKING: "thinking",
        AudioState.SPEAKING: "speaking",
    }[state]


async def async_main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config(args.config)
    if args.no_tts:
        config.tts.enabled = False
    if args.no_wake:
        config.wakeword.enabled = False
    if args.vad_debug:
        config.vad.debug = True
    if args.wake_debug:
        config.wakeword.debug = True
    if args.speech_mode:
        config.provider.speech_mode = args.speech_mode

    setup_logging(config.log_level)

    if args.list_devices:
        print(format_devices(list_devices()))
        return 0

    if args.diagnostics:
        report = collect_diagnostics(config)
        target = save_report(report, Path("assistant/logs/diagnostics.json"))
        print(report.to_json())
        logger.info("Diagnostics written to %s", target)
        return 0

    for warning in validate_runtime(config):
        logger.warning(warning)

    if args.native_interactive:
        return await run_native_interactive(config.provider)

    assistant = VantaAssistant(config)
    native_mode = not args.chatbot_mode
    if args.compare_providers:
        import json

        comparison = await compare_gemini_providers(config)
        target = Path("assistant/logs/provider_comparison.json")
        target.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
        print(json.dumps(comparison, indent=2))
        logger.info("Provider comparison written to %s", target)
        return 0

    if args.benchmark or args.fast_benchmark:
        report = await run_benchmarks(config, include_models=not args.fast_benchmark)
        target = save_benchmark(report, Path("assistant/logs/benchmark.json"))
        print(report.to_json())
        logger.info("Benchmark written to %s", target)
        return 0
    if args.stress:
        report = await run_stress(args.stress)
        print(report.to_json())
        return 0
    get_status().update("starting")
    if args.text:
        await assistant.run_text_turn(args.text, native_mode=native_mode)
        return 0

    try:
        await assistant.run_forever(push_to_talk=args.push_to_talk, native_mode=native_mode)
    except KeyboardInterrupt:
        await assistant.native_bridge.close()
        get_status().clear()
        logger.info("Vanta stopped")
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(async_main(sys.argv[1:])))


if __name__ == "__main__":
    main()
