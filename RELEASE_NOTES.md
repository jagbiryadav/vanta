# Vanta v0.1-alpha

First public alpha release of Vanta, a voice-native AI terminal environment for Gemini CLI.

## Highlights

- Persistent native Gemini CLI PTY bridge
- Voice prompt injection into the Gemini CLI session
- Push-to-talk mode
- Wake-word support with transitional OpenWakeWord model
- Local faster-whisper STT pipeline
- Piper TTS response playback
- Semantic speech layer that avoids reading terminal chrome, code, quota UI, and tool logs
- Process narration for searches, file work, shell preparation, and approvals
- Interruption-aware speech and generation handling
- Terminal-native minimal status overlay
- `vanta doctor` diagnostics
- Portable Windows ZIP build
- One-command installer bootstrap path

## Install

```powershell
iwr https://vanta.run/install.ps1 | iex
vanta doctor
vanta --push-to-talk
```

Portable users can download:

```text
vanta-v0.1-alpha-portable-win64.zip
```

## Known Alpha Limitations

- Windows-first release.
- Wake phrase is user-facing `Vanta` / `Hey Vanta`, but the acoustic model is still transitional `hey_jarvis_v0.1`.
- Push-to-talk is recommended for reliable testing.
- Gemini CLI authentication, sandboxing, and tool permissions are controlled by Gemini CLI.
- First launch downloads speech assets lazily and may take several minutes.

## Validation

Before this release:

```powershell
.\.venv\Scripts\python.exe -m compileall -q assistant vanta.py bootstrap.py
.\.venv\Scripts\python.exe -m unittest discover assistant/tests
.\packaging\build-alpha-release.ps1 -PortableOnly
```
