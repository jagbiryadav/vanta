from __future__ import annotations

import os
import shutil
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 compatibility
    import tomli as tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"


@dataclass(slots=True)
class AudioConfig:
    sample_rate: int = 16_000
    channels: int = 1
    frame_ms: int = 80
    input_device: int | str | None = None
    output_device: int | str | None = None

    @property
    def frame_samples(self) -> int:
        return int(self.sample_rate * self.frame_ms / 1000)


@dataclass(slots=True)
class WakeWordConfig:
    enabled: bool = True
    names: list[str] = field(default_factory=lambda: ["vanta", "hey vanta"])
    model_paths: list[str] = field(default_factory=list)
    threshold: float = 0.42
    cooldown_seconds: float = 1.2
    sample_stride: int = 1
    inference_framework: str = "onnx"
    debug: bool = False


@dataclass(slots=True)
class VADConfig:
    energy_threshold: float = 0.010
    min_speech_ms: int = 250
    silence_stop_ms: int = 3200
    max_record_seconds: float = 45.0
    pre_roll_ms: int = 400
    adaptive: bool = True
    noise_floor_alpha: float = 0.08
    threshold_multiplier: float = 3.0
    debug: bool = False


@dataclass(slots=True)
class STTConfig:
    model_size: str = "small"
    model_path: str = ""
    language: str | None = None
    device: str = "auto"
    gpu_compute_type: str = "int8_float16"
    cpu_compute_type: str = "int8"
    beam_size: int = 1
    vad_filter: bool = True
    preload: bool = False


@dataclass(slots=True)
class ProviderConfig:
    active: str = "auto"
    gemini_command: str = "gemini"
    gemini_args: list[str] = field(default_factory=lambda: ["-m", "gemini-3-flash-preview", "-p", "{prompt}", "--output-format", "stream-json"])
    gemini_cwd: str = "assistant/runtime/gemini"
    gemini_native_args: list[str] = field(default_factory=lambda: ["-m", "gemini-3-flash-preview", "--skip-trust"])
    native_bridge: bool = True
    persistent_native_session: bool = True
    pty_cols: int = 120
    pty_rows: int = 40
    speech_mode: str = "response-only"
    speech_status_cooldown_seconds: float = 4.0
    speech_audio_cooldown_seconds: float = 0.6
    gemini_api_model: str = "gemini-3-flash-preview"
    gemini_api_key_env: str = "GEMINI_API_KEY"
    gemini_api_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout_seconds: float = 120.0


@dataclass(slots=True)
class TTSConfig:
    engine: str = "piper"
    piper_command: str = "piper"
    piper_model: str = ""
    piper_config: str = ""
    voice_speed: float = 1.0
    sentence_streaming: bool = True
    min_chunk_chars: int = 32
    max_chunk_chars: int = 140
    enabled: bool = True
    warmup_text: str = "Vanta ready."
    warmup: bool = False


@dataclass(slots=True)
class AppConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    wakeword: WakeWordConfig = field(default_factory=WakeWordConfig)
    vad: VADConfig = field(default_factory=VADConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    provider: ProviderConfig = field(default_factory=ProviderConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    log_level: str = "INFO"
    activation_tone_hz: int = 880
    activation_tone_ms: int = 130


def _merge_dataclass(instance: Any, data: dict[str, Any]) -> None:
    for key, value in data.items():
        if hasattr(instance, key):
            if value == "":
                value = None
            setattr(instance, key, value)


def load_config(path: str | Path | None = None) -> AppConfig:
    config = AppConfig()
    config_path = Path(path) if path else BASE_DIR / "config.toml"

    if config_path.exists():
        with config_path.open("rb") as fh:
            raw = tomllib.load(fh)
        for section in ("audio", "wakeword", "vad", "stt", "provider", "tts"):
            if isinstance(raw.get(section), dict):
                _merge_dataclass(getattr(config, section), raw[section])
        if isinstance(raw.get("app"), dict):
            _merge_dataclass(config, raw["app"])

    _apply_env_overrides(config)
    return config


def _apply_env_overrides(config: AppConfig) -> None:
    if value := os.getenv("VANTA_PROVIDER") or os.getenv("HERMES_PROVIDER"):
        config.provider.active = value
    if value := os.getenv("VANTA_GEMINI_COMMAND") or os.getenv("HERMES_GEMINI_COMMAND"):
        config.provider.gemini_command = value
    if value := os.getenv("VANTA_PIPER_MODEL") or os.getenv("HERMES_PIPER_MODEL"):
        config.tts.piper_model = value
    if value := os.getenv("VANTA_INPUT_DEVICE") or os.getenv("HERMES_INPUT_DEVICE"):
        config.audio.input_device = _coerce_device(value)
    if value := os.getenv("VANTA_OUTPUT_DEVICE") or os.getenv("HERMES_OUTPUT_DEVICE"):
        config.audio.output_device = _coerce_device(value)
    if value := os.getenv("VANTA_STT_DEVICE") or os.getenv("HERMES_STT_DEVICE"):
        config.stt.device = value


def _coerce_device(value: str) -> int | str:
    try:
        return int(value)
    except ValueError:
        return value


def validate_runtime(config: AppConfig) -> list[str]:
    warnings: list[str] = []
    if config.provider.active in {"auto", "gemini", "gemini_cli", "cli"} and shutil.which(config.provider.gemini_command) is None:
        warnings.append(f"Gemini CLI command not found: {config.provider.gemini_command!r}")
    if config.tts.enabled and config.tts.engine == "piper":
        piper_path = Path(config.tts.piper_command)
        if not piper_path.exists() and shutil.which(config.tts.piper_command) is None:
            warnings.append(f"Piper command not found: {config.tts.piper_command!r}")
        if not config.tts.piper_model:
            warnings.append("Piper model path is not configured; set VANTA_PIPER_MODEL or tts.piper_model.")
    return warnings


def default_model_paths() -> dict[str, Path]:
    return {
        "whisper": MODELS_DIR / "whisper",
        "wakeword": MODELS_DIR / "wakeword",
        "piper": MODELS_DIR / "piper",
        "ffmpeg": MODELS_DIR / "ffmpeg",
    }
