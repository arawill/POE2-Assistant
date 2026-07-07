"""Microphone boundary for future voice capture."""

from __future__ import annotations


class Microphone:
    def __init__(self) -> None:
        self.active = False

    def start(self) -> None:
        self.active = True

    def stop(self) -> None:
        self.active = False
