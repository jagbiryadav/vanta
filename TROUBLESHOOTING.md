# Vanta Troubleshooting

## Run Diagnostics

```powershell
vanta doctor
```

Check:

- `audio_health.has_microphone`
- `audio_health.has_speaker`
- `gemini.version`
- `model_health.whisper_small.exists`
- `model_health.piper.exists`
- `model_health.wakeword.existing_count`

## Gemini Does Not Respond

Run:

```powershell
gemini --version
gemini -p "Reply with exactly: ok"
```

If Gemini opens an auth flow, complete Gemini CLI authentication first.

## Wake Word Is Unreliable

Run:

```powershell
vanta --wake-debug
```

Wake metrics are stored locally in:

```text
assistant/logs/wake_metrics.jsonl
```

The current acoustic model is transitional. A dedicated Vanta wake model is still required for launch-grade wake reliability.

## Audio Device Issues

List devices:

```powershell
vanta --list-devices
```

Set a specific input/output device in `assistant/config.toml` if Windows picks the wrong device.

## Reset Runtime

```powershell
vanta setup --force
```

For repo development builds:

```powershell
.\repair.ps1
```

## First Launch Shows Technical Output

Normal setup should only show semantic states. Run debug setup only when diagnosing:

```powershell
vanta setup --debug
```

Installer debug mode:

```powershell
$env:VANTA_DEBUG_SETUP="1"
iwr https://vanta.run/install.ps1 | iex
```
