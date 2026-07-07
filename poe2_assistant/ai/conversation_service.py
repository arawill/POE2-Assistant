"""Conversation orchestration for chat UI and voice."""

from __future__ import annotations

from datetime import datetime, timezone

from .clanker_prompt import build_system_prompt
from .provider import AIProvider
from .tools import ClankerTools
from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.core.game_state import GameStateStore


class ConversationService:
    def __init__(
        self,
        provider: AIProvider,
        tools: ClankerTools,
        game_state: GameStateStore,
        event_bus: EventBus | None,
        personality: str = "concise",
    ) -> None:
        self.provider = provider
        self.tools = tools
        self.game_state = game_state
        self.event_bus = event_bus
        self.personality = personality

    def send_user_message(self, message: str) -> dict[str, object]:
        payload = self._message_payload("user", message)
        self._publish("conversation_message", payload)
        self.game_state.set_conversation_status("thinking")

        context = self._small_context_for_model(message)
        response = self.provider.generate(
            system_prompt=build_system_prompt(self.personality),
            user_message=message,
            context=context,
        )

        assistant_payload = self._message_payload("assistant", response)
        self._publish("conversation_message", assistant_payload)
        self.game_state.set_conversation_status("idle")
        return assistant_payload

    def _small_context_for_model(self, message: str) -> dict[str, object]:
        lower = message.casefold()
        context: dict[str, object] = {
            "assistant_status": self.game_state.snapshot().get("assistant_status"),
        }
        if "currency" in lower or "currenc" in lower:
            context.update(self.tools.get_current_currencies())
        if "item" in lower or "objeto" in lower or "mod" in lower:
            context.update(self.tools.get_last_scanned_item())
        return context

    def _message_payload(self, role: str, content: str) -> dict[str, object]:
        return {
            "role": role,
            "content": content,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    def _publish(self, event_name: str, payload: object) -> None:
        if self.event_bus is not None:
            self.event_bus.publish(event_name, payload)
