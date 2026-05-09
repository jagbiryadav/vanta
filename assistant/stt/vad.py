from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from assistant.config import AudioConfig, VADConfig


@dataclass(slots=True)
class VADState:
    speech_ms: int = 0
    silence_ms: int = 0
    started: bool = False
    noise_floor: float = 0.0
    threshold: float = 0.0


class EnergyVAD:
    """Small energy-based VAD for low-latency stop detection.

    faster-whisper can still run its own VAD filter during transcription; this
    class exists to stop microphone capture quickly without loading a large VAD.
    """

    def __init__(self, vad_config: VADConfig, audio_config: AudioConfig) -> None:
        self.vad_config = vad_config
        self.audio_config = audio_config
        self.state = VADState()

    def reset(self) -> None:
        self.state = VADState(threshold=self.vad_config.energy_threshold)

    def rms(self, frame: np.ndarray) -> float:
        flattened = frame.reshape(-1).astype("float32")
        if flattened.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(flattened))))

    def is_speech(self, frame: np.ndarray) -> bool:
        energy = self.rms(frame)
        return energy >= self.current_threshold()

    def current_threshold(self) -> float:
        adaptive_threshold = self.state.noise_floor * self.vad_config.threshold_multiplier
        return max(self.vad_config.energy_threshold, adaptive_threshold)

    def accept(self, frame: np.ndarray) -> bool:
        energy = self.rms(frame)
        threshold = self.current_threshold()
        speech = energy >= threshold
        frame_ms = self.audio_config.frame_ms
        self.state.threshold = threshold

        if speech:
            self.state.speech_ms += frame_ms
            self.state.silence_ms = 0
            if self.state.speech_ms >= self.vad_config.min_speech_ms:
                self.state.started = True
        else:
            if self.vad_config.adaptive:
                alpha = self.vad_config.noise_floor_alpha
                if self.state.noise_floor <= 0:
                    self.state.noise_floor = energy
                else:
                    self.state.noise_floor = (1 - alpha) * self.state.noise_floor + alpha * energy
            if self.state.started:
                self.state.silence_ms += frame_ms
            else:
                self.state.speech_ms = 0
        return speech

    def should_stop(self) -> bool:
        return self.state.started and self.state.silence_ms >= self.vad_config.silence_stop_ms
