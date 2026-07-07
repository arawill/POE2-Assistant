"""Audio playback boundary for future voice responses."""

from __future__ import annotations


class AudioPlayer:
    def __init__(self) -> None:
        self.active = False

    def play(self, audio: bytes) -> None:
        self.active = bool(audio)

    def stop(self) -> None:
        self.active = False
