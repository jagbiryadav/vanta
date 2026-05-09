# Vanta

Vanta is a voice-native AI terminal environment for Gemini CLI.

It adds a local voice layer on top of the native Gemini CLI experience: wake word or push-to-talk input, local speech transcription, semantic speech output, terminal-native status overlays, and interruption-aware conversation.

Vanta is not a chatbot wrapper and does not try to replace Gemini CLI. Gemini remains the primary terminal interface.

> Alpha status: Vanta v0.1-alpha is experimental, Windows-first, and intended for early testers.

## Features

- Voice interaction for Gemini CLI
- Push-to-talk mode for reliable testing
- Wake-word support with OpenWakeWord
- Local speech-to-text with faster-whisper
- Piper TTS speech output
- Semantic narration for search, tool use, approvals, and progress
- Interruption-aware speech and generation flow
- Native Gemini CLI PTY bridge with session continuity
- Shell/file approval workflow awareness
- Terminal-native single-line status overlay
- Local diagnostics with `vanta doctor`

## Install

Primary install flow:

```powershell
iwr https://vanta.run/install.ps1 | iex
```

Alpha fallback install from GitHub:

```powershell
iwr https://raw.githubusercontent.com/jagbiryadav/vanta/main/install.ps1 | iex
```

Portable ZIP:

Download `vanta-v0.1-alpha-portable-win64.zip` from the GitHub release, extract it, then run:

```powershell
.\vanta.cmd doctor
.\vanta.cmd --push-to-talk
```

First launch downloads speech models lazily and shows a quiet setup flow:

```text
[first-time setup]
[downloading speech model: Whisper Small]
[preparing voice engine]
[configuring wake word]
[configuring Vanta]
Vanta setup complete.
```

## Quick Start

```powershell
vanta
vanta --push-to-talk
vanta doctor
```

Useful modes:

```powershell
vanta --text "Vanta ready?"
vanta --no-voice
vanta --interactive
vanta --list-devices
```

Push-to-talk is the recommended alpha path:

```powershell
vanta --push-to-talk
```

Press `Ctrl+Space` or `Enter`, speak naturally, then pause. Vanta transcribes your speech locally and injects the prompt into the persistent Gemini CLI session.

## Project Direction

Vanta is designed as a voice operating layer for the terminal:

```text
voice input -> local STT -> Gemini CLI -> semantic parser -> optional TTS
```

The terminal UI stays native. Vanta only adds voice input, speech output, interruption handling, and semantic status overlays.

## Requirements

- Windows 10/11
- Microphone and speaker
- Gemini CLI account/authentication
- Internet access for first-launch dependency/model downloads

The installer attempts to prepare required runtime pieces automatically, including Python environment setup, ffmpeg, Node.js/Gemini CLI, and model downloads where possible.

## Wake Word

User-facing wake phrases:

```text
Vanta
Hey Vanta
```

Alpha limitation: the current acoustic OpenWakeWord model is transitional and still based on `hey_jarvis_v0.1`. Vanta maps that model to the user-facing Vanta phrase until a dedicated `hey_vanta` model is trained.

For reliable alpha testing, use:

```powershell
vanta --push-to-talk
```

## Screenshots

Demo assets are placeholders for the first alpha repository. Terminal screenshots and GIFs will be added as the public build stabilizes.

![Vanta terminal demo placeholder](assistant/assets/terminal-demo-placeholder.svg)

```text
[ready]              Native Gemini CLI remains visible
[listening]          Voice capture is active
[approval required]  Gemini is waiting for a decision
```

## Development

From the repo root:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe bootstrap.py --skip-models
.\.venv\Scripts\python.exe -m unittest discover assistant/tests
.\vanta.cmd doctor
```

Build the alpha portable ZIP:

```powershell
.\packaging\build-alpha-release.ps1 -PortableOnly
```

## Diagnostics

```powershell
vanta doctor
vanta --wake-debug
vanta --vad-debug --push-to-talk
```

Diagnostics are local-only by default and written under `assistant/logs`.

## Known Alpha Limitations

- Windows-first support.
- Wake word model is transitional; push-to-talk is more reliable.
- Gemini CLI auth and tool permissions are still governed by Gemini CLI.
- Native interactive keyboard/mouse mode is separate from the voice overlay mode.
- First launch may take time while Python packages and speech models are prepared.

## License

MIT. See [LICENSE](LICENSE).
