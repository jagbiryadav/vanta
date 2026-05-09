from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class AudioDevice:
    index: int
    name: str
    max_input_channels: int
    max_output_channels: int
    default_sample_rate: float


def list_devices() -> list[AudioDevice]:
    try:
        import sounddevice as sd
    except Exception as exc:  # pragma: no cover - depends on native runtime
        raise RuntimeError("sounddevice is required to list audio devices") from exc

    devices: list[AudioDevice] = []
    for index, device in enumerate(sd.query_devices()):
        typed: dict[str, Any] = dict(device)
        devices.append(
            AudioDevice(
                index=index,
                name=str(typed.get("name", "")),
                max_input_channels=int(typed.get("max_input_channels", 0)),
                max_output_channels=int(typed.get("max_output_channels", 0)),
                default_sample_rate=float(typed.get("default_samplerate", 0.0)),
            )
        )
    return devices


def format_devices(devices: list[AudioDevice]) -> str:
    lines = ["index | in | out | rate | name"]
    for device in devices:
        lines.append(
            f"{device.index:>5} | {device.max_input_channels:>2} | "
            f"{device.max_output_channels:>3} | {device.default_sample_rate:>7.0f} | {device.name}"
        )
    return "\n".join(lines)
