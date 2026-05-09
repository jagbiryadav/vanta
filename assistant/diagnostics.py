from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from assistant.audio.devices import list_devices
from assistant.config import AppConfig, default_model_paths, validate_runtime
from assistant.wakeword.metrics import summarize_wake_metrics


@dataclass(slots=True)
class DiagnosticsReport:
    os: dict[str, str]
    python: dict[str, str]
    executables: dict[str, str | None]
    cuda: dict[str, Any]
    packages: dict[str, bool]
    audio_devices: list[dict[str, Any]]
    model_paths: dict[str, str]
    model_health: dict[str, Any]
    gemini: dict[str, Any]
    audio_health: dict[str, Any]
    wake_metrics: dict[str, Any]
    warnings: list[str]

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def collect_diagnostics(config: AppConfig) -> DiagnosticsReport:
    executables = {
        name: shutil.which(name)
        for name in ("ffmpeg", "gemini", "node", "npm", "piper", "nvidia-smi")
    }
    configured_piper = Path(config.tts.piper_command)
    if configured_piper.exists():
        executables["piper"] = str(configured_piper)
    packages = {
        name: importlib.util.find_spec(name) is not None
        for name in (
            "ctranslate2",
            "faster_whisper",
            "huggingface_hub",
            "httpx",
            "numpy",
            "openwakeword",
            "psutil",
            "pydub",
            "rich",
            "scipy",
            "sounddevice",
            "torch",
            "torchaudio",
            "webrtcvad",
        )
    }
    audio_devices: list[dict[str, Any]]
    try:
        audio_devices = [asdict(device) for device in list_devices()]
    except Exception as exc:
        audio_devices = [{"error": str(exc)}]

    return DiagnosticsReport(
        os={
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
        },
        python={"version": sys.version, "executable": sys.executable},
        executables=executables,
        cuda=_cuda_info(),
        packages=packages,
        audio_devices=audio_devices,
        model_paths={key: str(path) for key, path in default_model_paths().items()},
        model_health=_model_health(config),
        gemini=_gemini_health(config),
        audio_health=_audio_health(audio_devices),
        wake_metrics=summarize_wake_metrics(),
        warnings=[
            *validate_runtime(config),
            f"{config.provider.gemini_api_key_env} set: {bool(os.getenv(config.provider.gemini_api_key_env) or os.getenv('GOOGLE_API_KEY'))}",
        ],
    )


def save_report(report: DiagnosticsReport, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report.to_json(), encoding="utf-8")
    return target


def _cuda_info() -> dict[str, Any]:
    info: dict[str, Any] = {"available": False, "gpu": None, "torch_cuda": False}
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            output = subprocess.check_output(
                [
                    nvidia_smi,
                    "--query-gpu=name,driver_version,memory.total",
                    "--format=csv,noheader",
                ],
                text=True,
                stderr=subprocess.STDOUT,
                timeout=5,
            ).strip()
            info["available"] = bool(output)
            info["gpu"] = output
        except Exception as exc:
            info["nvidia_smi_error"] = str(exc)

    try:
        import torch

        info["torch_cuda"] = bool(torch.cuda.is_available())
        if torch.cuda.is_available():
            info["torch_device"] = torch.cuda.get_device_name(0)
    except Exception as exc:
        info["torch_error"] = str(exc)
    return info


def _model_health(config: AppConfig) -> dict[str, Any]:
    whisper_path = Path(config.stt.model_path) if config.stt.model_path else default_model_paths()["whisper"] / "small"
    piper_model = Path(config.tts.piper_model) if config.tts.piper_model else None
    wake_paths = [Path(path) for path in config.wakeword.model_paths]
    return {
        "whisper_small": {
            "path": str(whisper_path),
            "exists": (whisper_path / "model.bin").exists(),
        },
        "piper": {
            "path": str(piper_model) if piper_model else "",
            "exists": bool(piper_model and piper_model.exists()),
        },
        "wakeword": {
            "configured": [str(path) for path in wake_paths],
            "existing_count": sum(1 for path in wake_paths if path.exists()),
            "transitional_model": any("hey_jarvis" in path.name for path in wake_paths),
        },
    }


def _gemini_health(config: AppConfig) -> dict[str, Any]:
    command = shutil.which(config.provider.gemini_command)
    result: dict[str, Any] = {"command": command, "version": None, "auth_hint": None}
    if not command:
        result["auth_hint"] = "Gemini CLI is not installed or not on PATH."
        return result
    try:
        output = subprocess.check_output(
            [command, "--version"],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=10,
        ).strip()
        result["version"] = output
    except Exception as exc:
        result["version_error"] = str(exc)
    return result


def _audio_health(audio_devices: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [device for device in audio_devices if "error" not in device]
    inputs = [device for device in usable if int(device.get("max_input_channels") or 0) > 0]
    outputs = [device for device in usable if int(device.get("max_output_channels") or 0) > 0]
    sample_16k_inputs = [device for device in inputs if float(device.get("default_sample_rate") or 0) == 16000.0]
    return {
        "input_devices": len(inputs),
        "output_devices": len(outputs),
        "has_microphone": bool(inputs),
        "has_speaker": bool(outputs),
        "native_16khz_inputs": len(sample_16k_inputs),
    }
