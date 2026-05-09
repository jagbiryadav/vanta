# PyInstaller baseline for future single-folder Windows builds.
# Build from repo root with:
#   pyinstaller packaging/pyinstaller/vanta.spec

from pathlib import Path


root = Path.cwd()

a = Analysis(
    [str(root / "vanta.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[
        (str(root / "assistant" / "requirements.txt"), "assistant"),
        (str(root / "assistant" / "config.example.toml"), "assistant"),
    ],
    hiddenimports=[
        "assistant.main",
        "assistant.providers.native_cli",
        "assistant.providers.gemini_cli",
        "assistant.providers.gemini_api",
        "assistant.tts.engine",
        "assistant.stt.transcriber",
        "assistant.wakeword.engine",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="vanta",
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="vanta",
)
