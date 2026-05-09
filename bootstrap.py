from __future__ import annotations

import argparse
import importlib.util
import contextlib
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import time
import warnings
from pathlib import Path
from urllib.request import urlretrieve


ROOT = Path(__file__).resolve().parent
ASSISTANT = ROOT / "assistant"
MODELS = ASSISTANT / "models"
LOGS = ASSISTANT / "logs"
CONFIG = ASSISTANT / "config.toml"
BOOTSTRAP_OUTPUT = LOGS / "bootstrap-output.log"
DEBUG = False

PIPER_REPO = "rhasspy/piper-voices"
PIPER_EN_FILES = [
    "en/en_US/lessac/low/en_US-lessac-low.onnx",
    "en/en_US/lessac/low/en_US-lessac-low.onnx.json",
]
PIPER_HI_CANDIDATES = [
    "hi/hi_IN/male/medium/hi_IN-male-medium.onnx",
    "hi/hi_IN/male/medium/hi_IN-male-medium.onnx.json",
    "hi/hi_IN/female/medium/hi_IN-female-medium.onnx",
    "hi/hi_IN/female/medium/hi_IN-female-medium.onnx.json",
]


def main() -> int:
    global DEBUG
    parser = argparse.ArgumentParser(description="Bootstrap Vanta Voice OS")
    parser.add_argument("--skip-install", action="store_true", help="Do not pip install requirements")
    parser.add_argument("--skip-models", action="store_true", help="Do not download model assets")
    parser.add_argument("--skip-system", action="store_true", help="Do not install system tools")
    parser.add_argument("--force", action="store_true", help="Re-run downloads even if files exist")
    parser.add_argument("--debug", action="store_true", help="Show raw installer and download output")
    args = parser.parse_args()
    DEBUG = args.debug or os.environ.get("VANTA_DEBUG_SETUP") == "1"

    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("PYTHONWARNINGS", "ignore")
    if not DEBUG:
        warnings.filterwarnings("ignore")
        logging.disable(logging.WARNING)

    LOGS.mkdir(parents=True, exist_ok=True)
    if not DEBUG:
        BOOTSTRAP_OUTPUT.write_text("", encoding="utf-8")
    for subdir in ("whisper", "wakeword", "piper", "ffmpeg"):
        (MODELS / subdir).mkdir(parents=True, exist_ok=True)

    report: dict[str, object] = {
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version,
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "steps": [],
        "errors": [],
    }

    if not args.skip_system:
        run_step(report, "system_dependencies", install_system_dependencies)
    if not args.skip_install:
        run_step(report, "python_dependencies", install_python_dependencies)
    if not args.skip_models:
        run_step(report, "models", lambda: download_models(force=args.force))

    run_step(report, "config", write_config)
    write_json(LOGS / "bootstrap.json", report)
    if report["errors"]:
        print("[error] Vanta setup could not complete.")
        print(f"[error] Details were saved to {LOGS / 'bootstrap.json'}")
        if not DEBUG:
            print(f"[error] Run `vanta setup --debug` for raw installer output.")
        return 1
    print("Vanta setup complete.")
    return 0


def run_step(report: dict[str, object], name: str, fn) -> None:
    started = time.perf_counter()
    try:
        if name == "system_dependencies":
            setup_status("checking system tools")
        elif name == "python_dependencies":
            setup_status("preparing voice runtime")
        elif name == "models":
            setup_status("first-time setup")
        elif name == "config":
            setup_status("configuring Vanta")
        result = fn()
        report["steps"].append({"name": name, "seconds": time.perf_counter() - started, "result": result})
    except Exception as exc:
        message = f"{name}: {exc}"
        report["errors"].append(message)
        report["steps"].append({"name": name, "seconds": time.perf_counter() - started, "error": str(exc)})
        if DEBUG:
            print(f"[warn] {message}")


def setup_status(message: str) -> None:
    print(f"[{message}]", flush=True)


def run_command(command: list[str], **kwargs) -> int:
    if DEBUG:
        return subprocess.call(command, **kwargs)
    with BOOTSTRAP_OUTPUT.open("a", encoding="utf-8", errors="replace") as log:
        log.write(f"\n$ {' '.join(command)}\n")
        log.flush()
        return subprocess.call(command, stdout=log, stderr=subprocess.STDOUT, **kwargs)


def check_command(command: list[str], **kwargs) -> None:
    code = run_command(command, **kwargs)
    if code != 0:
        raise subprocess.CalledProcessError(code, command)


@contextlib.contextmanager
def quiet_library_output():
    if DEBUG:
        yield
        return
    with BOOTSTRAP_OUTPUT.open("a", encoding="utf-8", errors="replace") as log:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            yield


def install_python_dependencies() -> dict[str, object]:
    pip = [sys.executable, "-m", "pip"]
    check_command([*pip, "install", "--upgrade", "pip", "setuptools", "wheel"])

    req = ASSISTANT / "requirements.txt"
    check_command([*pip, "install", "--upgrade", "-r", str(req)])

    cuda = False if os.environ.get("VANTA_FORCE_CPU_TORCH") == "1" else has_nvidia_gpu()
    torch_index = "https://download.pytorch.org/whl/cu128" if cuda else "https://download.pytorch.org/whl/cpu"
    if not torch_runtime_ok(expect_cuda=cuda):
        setup_status("optimizing speech runtime")
        check_command([*pip, "install", "--upgrade", "--force-reinstall", "torch", "torchaudio", "--index-url", torch_index])
    return {"cuda_gpu_detected": cuda, "torch_index": torch_index}


def install_system_dependencies() -> dict[str, object]:
    result: dict[str, object] = {
        "ffmpeg_before": shutil.which("ffmpeg"),
        "node_before": shutil.which("node"),
        "gemini_before": shutil.which("gemini"),
    }

    if platform.system() == "Windows":
        winget = shutil.which("winget")
        choco = shutil.which("choco")
        if not shutil.which("ffmpeg") and winget:
            code = run_command(
                [
                    winget,
                    "install",
                    "--id",
                    "Gyan.FFmpeg",
                    "-e",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                    "--silent",
                ]
            )
            result["winget_ffmpeg_exit"] = code
        if not shutil.which("ffmpeg") and choco:
            code = run_command([choco, "install", "ffmpeg", "-y", "--no-progress"])
            result["choco_ffmpeg_exit"] = code
        if not shutil.which("node") and winget:
            code = run_command(
                [
                    winget,
                    "install",
                    "--id",
                    "OpenJS.NodeJS.LTS",
                    "-e",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                    "--silent",
                ]
            )
            result["winget_node_exit"] = code
    elif shutil.which("apt-get"):
        run_command(["sudo", "apt-get", "update"])
        run_command(["sudo", "apt-get", "install", "-y", "ffmpeg", "nodejs", "npm", "portaudio19-dev"])

    npm = shutil.which("npm")
    if not shutil.which("gemini") and npm:
        code = run_command([npm, "install", "-g", "@google/gemini-cli"])
        result["npm_gemini_cli_exit"] = code

    result["ffmpeg_after"] = shutil.which("ffmpeg")
    result["node_after"] = shutil.which("node")
    result["gemini_after"] = shutil.which("gemini")
    return result


def download_models(force: bool = False) -> dict[str, object]:
    ensure_package("huggingface_hub")
    from huggingface_hub import hf_hub_download, snapshot_download

    whisper_dir = MODELS / "whisper" / "small"
    if force or not (whisper_dir / "model.bin").exists():
        setup_status("downloading speech model: Whisper Small")
        with quiet_library_output():
            snapshot_download(
                repo_id="Systran/faster-whisper-small",
                local_dir=str(whisper_dir),
                local_dir_use_symlinks=False,
                resume_download=True,
            )
    else:
        setup_status("speech model ready")

    piper_dir = MODELS / "piper"
    setup_status("preparing voice engine")
    for filename in PIPER_EN_FILES:
        with quiet_library_output():
            hf_hub_download(
                repo_id=PIPER_REPO,
                filename=filename,
                local_dir=str(piper_dir),
                local_dir_use_symlinks=False,
                resume_download=True,
            )

    hindi_downloaded: list[str] = []
    for filename in PIPER_HI_CANDIDATES:
        try:
            with quiet_library_output():
                hf_hub_download(
                    repo_id=PIPER_REPO,
                    filename=filename,
                    local_dir=str(piper_dir),
                    local_dir_use_symlinks=False,
                    resume_download=True,
                )
            hindi_downloaded.append(filename)
        except Exception:
            continue

    setup_status("configuring wake word")
    wakeword_models = prepare_wakeword_models(force=force)
    return {
        "whisper": str(whisper_dir),
        "piper_english": PIPER_EN_FILES,
        "piper_hindi_optional": hindi_downloaded,
        "wakeword_models": wakeword_models,
    }


def prepare_wakeword_models(force: bool = False) -> list[str]:
    wake_dir = MODELS / "wakeword"
    wake_dir.mkdir(parents=True, exist_ok=True)
    models: list[str] = []

    try:
        from openwakeword import utils as ow_utils

        with quiet_library_output():
            ow_utils.download_models()
    except Exception:
        pass

    spec = importlib.util.find_spec("openwakeword")
    if spec and spec.origin:
        package_dir = Path(spec.origin).resolve().parent
        for pattern in ("**/*.tflite", "**/*.onnx"):
            for source in package_dir.glob(pattern):
                if source.is_file():
                    target = wake_dir / source.name
                    if force or not target.exists():
                        shutil.copy2(source, target)
                    models.append(str(target))

    return sorted(set(models))


def write_config() -> dict[str, object]:
    piper_command = ROOT / ".venv" / "Scripts" / "piper.exe"
    if not piper_command.exists():
        piper_command = Path(shutil.which("piper") or "piper")
    piper_model = MODELS / "piper" / "en" / "en_US" / "lessac" / "low" / "en_US-lessac-low.onnx"
    piper_config = MODELS / "piper" / "en" / "en_US" / "lessac" / "low" / "en_US-lessac-low.onnx.json"
    whisper_path = MODELS / "whisper" / "small"
    wake_candidates = [
        path
        for path in (MODELS / "wakeword").glob("*.onnx")
        if path.name.startswith(("hey_", "alexa_")) and "_v" in path.name
    ]
    preferred = [path for path in wake_candidates if "hey_jarvis" in path.name]
    wake_paths = sorted(str(path).replace("\\", "/") for path in (preferred or wake_candidates))
    if not wake_paths:
        tflite_candidates = [
            path
            for path in (MODELS / "wakeword").glob("*.tflite")
            if path.name.startswith(("hey_", "alexa_")) and "_v" in path.name
        ]
        preferred = [path for path in tflite_candidates if "hey_jarvis" in path.name]
        wake_paths = sorted(str(path).replace("\\", "/") for path in (preferred or tflite_candidates))

    config = f'''[app]
log_level = "INFO"
activation_tone_hz = 880
activation_tone_ms = 120

[audio]
sample_rate = 16000
channels = 1
frame_ms = 60
input_device = ""
output_device = ""

[wakeword]
enabled = true
names = ["vanta", "hey vanta"]
model_paths = {json.dumps(wake_paths)}
threshold = 0.50
cooldown_seconds = 1.0
sample_stride = 1
inference_framework = "onnx"
debug = false

[vad]
energy_threshold = 0.010
min_speech_ms = 220
silence_stop_ms = 3200
max_record_seconds = 45.0
pre_roll_ms = 400
adaptive = true
noise_floor_alpha = 0.08
threshold_multiplier = 3.0
debug = false

[stt]
model_size = "small"
model_path = "{str(whisper_path).replace(chr(92), "/") if whisper_path.exists() else ""}"
language = ""
device = "auto"
gpu_compute_type = "int8_float16"
cpu_compute_type = "int8"
beam_size = 1
vad_filter = true
preload = false

[provider]
active = "auto"
gemini_command = "gemini"
gemini_args = ["-m", "gemini-3-flash-preview", "-p", "{{prompt}}", "--output-format", "stream-json"]
gemini_cwd = "assistant/runtime/gemini"
gemini_native_args = ["-m", "gemini-3-flash-preview", "--skip-trust"]
native_bridge = true
gemini_api_model = "gemini-3-flash-preview"
gemini_api_key_env = "GEMINI_API_KEY"
gemini_api_base_url = "https://generativelanguage.googleapis.com/v1beta"
timeout_seconds = 120.0

[tts]
engine = "piper"
piper_command = "{str(piper_command).replace(chr(92), "/")}"
piper_model = "{str(piper_model).replace(chr(92), "/") if piper_model.exists() else ""}"
piper_config = "{str(piper_config).replace(chr(92), "/") if piper_config.exists() else ""}"
voice_speed = 1.0
sentence_streaming = true
min_chunk_chars = 32
max_chunk_chars = 140
enabled = true
warmup_text = "Vanta ready."
warmup = false
'''
    CONFIG.write_text(config, encoding="utf-8")
    return {"config": str(CONFIG), "wakeword_model_count": len(wake_paths)}


def has_nvidia_gpu() -> bool:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return False
    try:
        output = subprocess.check_output([nvidia_smi, "-L"], text=True, stderr=subprocess.STDOUT, timeout=5)
        return "GPU" in output
    except Exception:
        return False


def torch_runtime_ok(expect_cuda: bool) -> bool:
    try:
        import torch

        if expect_cuda:
            return bool(torch.cuda.is_available())
        return True
    except Exception:
        return False


def ensure_package(name: str) -> None:
    if importlib.util.find_spec(name) is None:
        check_command([sys.executable, "-m", "pip", "install", name])


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
