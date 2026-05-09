from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
from pathlib import Path

from assistant.main import async_main


ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "assistant" / "config.toml"
MODELS = ROOT / "assistant" / "models"
BOOTSTRAP = ROOT / "bootstrap.py"
COMMANDS = {"setup", "doctor", "diagnostics", "update"}


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] in COMMANDS:
        command = argv.pop(0)
        if command == "setup":
            setup_parser = argparse.ArgumentParser(prog="vanta setup")
            setup_parser.add_argument("--force", action="store_true")
            setup_parser.add_argument("--debug", action="store_true", help="Show raw setup output")
            args = setup_parser.parse_args(argv)
            return run_setup(force=args.force, debug=args.debug)
        if command in {"doctor", "diagnostics"}:
            os.environ["VANTA_STATUS_OVERLAY"] = "0"
            return run_assistant(["--diagnostics", *argv])
        if command == "update":
            return run_update()

    parser = build_parser()
    args, passthrough = parser.parse_known_args(argv)

    ensure_first_launch_ready()

    assistant_args: list[str] = []
    if args.interactive:
        assistant_args.append("--native-interactive")
    if args.text:
        assistant_args.extend(["--text", args.text])
    if args.no_voice:
        assistant_args.append("--no-tts")
    if args.push_to_talk:
        assistant_args.append("--push-to-talk")
    assistant_args.extend(passthrough)
    return run_assistant(assistant_args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vanta",
        description="Vanta voice-native Gemini terminal",
        epilog="Commands: setup, doctor, update. Other flags are passed through to the Vanta runtime.",
    )
    parser.add_argument("--interactive", action="store_true", help="Launch untouched Gemini CLI")
    parser.add_argument("--text", help="Send one prompt and exit")
    parser.add_argument("--no-voice", action="store_true", help="Disable spoken output")
    parser.add_argument("--push-to-talk", action="store_true", help="Use push-to-talk voice capture")
    parser.add_argument("--force", action="store_true", help="Force setup/update work where supported")
    return parser


def ensure_first_launch_ready() -> None:
    missing = []
    if not CONFIG.exists():
        missing.append("config")
    if not (MODELS / "whisper" / "small" / "model.bin").exists():
        missing.append("whisper")
    if not list((MODELS / "wakeword").glob("*.onnx")):
        missing.append("wakeword")
    if not list((MODELS / "piper").glob("**/*.onnx")):
        missing.append("piper")
    if missing:
        print("[first-time setup]")
        code = run_setup(force=False, skip_install=True)
        if code != 0:
            raise SystemExit(code)


def run_setup(force: bool = False, skip_install: bool = False, debug: bool = False) -> int:
    command = [sys.executable, str(BOOTSTRAP)]
    if force:
        command.append("--force")
    if skip_install:
        command.append("--skip-install")
    if debug:
        command.append("--debug")
    return subprocess.call(command, cwd=ROOT)


def run_update() -> int:
    print("[update] checking Vanta runtime")
    if (ROOT / ".git").exists():
        code = subprocess.call(["git", "pull", "--ff-only"], cwd=ROOT)
        if code != 0:
            return code
    code = run_setup(force=False)
    if code == 0:
        print("[update] Vanta is up to date")
    return code


def run_assistant(args: list[str]) -> int:
    return asyncio.run(async_main(args))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
