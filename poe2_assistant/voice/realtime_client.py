"""Placeholder realtime client boundary.

The concrete network implementation is intentionally isolated so the overlay
can run without an API key or audio devices.
"""

from __future__ import annotations


class RealtimeClient:
    def __init__(self, api_key: str | None = None, voice: str = "cedar") -> None:
        self.api_key = api_key
        self.voice = voice
        self.connected = False

    def connect(self) -> None:
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY no configurada para voz.")
        self.connected = True

    def close(self) -> None:
        self.connected = False
