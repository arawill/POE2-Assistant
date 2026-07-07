"""Stateful voice controller for Clanker."""

from __future__ import annotations

from typing import Any

from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.core.game_state import GameStateStore


DEFAULT_VOICE_CONFIG: dict[str, Any] = {
    "language": "es",
    "locale": "es-ES",
    "assistant_name": "Clanker",
    "voice": "cedar",
    "voice_instructions": (
        "Habla en espanol de Espana con tono calmado, tecnologico, claro y "
        "ligeramente sarcastico. Pronuncia correctamente los terminos ingleses "
        "de Path of Exile 2."
    ),
    "mode": "push_to_talk",
    "interruptible": True,
}


class VoiceController:
    def __init__(
        self,
        game_state: GameStateStore,
        event_bus: EventBus | None,
        settings: dict[str, Any],
    ) -> None:
        self.game_state = game_state
        self.event_bus = event_bus
        self.settings = {**DEFAULT_VOICE_CONFIG, **settings}
        self.enabled = bool(self.settings.get("enabled", False))
        self.muted = not self.enabled
        self.listening = False
        self._set_status("disabled" if not self.enabled else "idle")

    def toggle_enabled(self) -> bool:
        self.enabled = not self.enabled
        self.muted = not self.enabled
        self._set_status("idle" if self.enabled else "disabled")
        return self.enabled

    def mute(self) -> None:
        self.muted = True
        self.listening = False
        self._set_status("muted")

    def unmute(self) -> None:
        self.muted = False
        self._set_status("idle")

    def start_push_to_talk(self) -> None:
        if not self.enabled or self.muted:
            return
        self.listening = True
        self._set_status("listening")

    def stop_push_to_talk(self) -> None:
        if not self.enabled:
            return
        self.listening = False
        self._set_status("idle")

    def close(self) -> None:
        self.listening = False
        self._set_status("disabled")

    def _set_status(self, status: str) -> None:
        self.game_state.set_voice_status(status)
        if self.event_bus is not None:
            self.event_bus.publish("voice_status_changed", {"status": status})
