"""Thin facade for Clanker chat interactions."""

from __future__ import annotations

from .conversation_service import ConversationService


class ClankerAgent:
    def __init__(self, conversation: ConversationService) -> None:
        self.conversation = conversation

    def ask(self, message: str) -> dict[str, object]:
        return self.conversation.send_user_message(message)
