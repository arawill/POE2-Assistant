"""Read-only local tools available to Clanker."""

from __future__ import annotations

from typing import Any

from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.core.app_state import AppState
from poe2_assistant.mod_database import ModDatabase


WATCHED_CURRENCIES = (
    "exalted_orb",
    "chaos_orb",
    "divine_orb",
    "mirror_of_kalandra",
)


class ClankerTools:
    def __init__(
        self,
        game_state: AppState,
        mod_database: ModDatabase,
        settings: dict[str, Any],
        event_bus: EventBus | None = None,
    ) -> None:
        self.game_state = game_state
        self.mod_database = mod_database
        self.settings = settings
        self.event_bus = event_bus

    def get_current_currencies(self) -> dict[str, Any]:
        snapshot = self.game_state.snapshot()
        currencies = snapshot.get("currencies", {})
        if not isinstance(currencies, dict):
            currencies = {}
        return {
            name: currencies.get(name)
            for name in WATCHED_CURRENCIES
        }

    def get_last_scanned_item(self) -> dict[str, Any]:
        return {"last_item": self.game_state.snapshot().get("last_item")}

    def get_recent_items(self, limit: int = 5) -> dict[str, Any]:
        history = self.game_state.snapshot().get("item_history", [])
        if not isinstance(history, list):
            history = []
        return {"items": history[-max(0, limit):]}

    def get_game_state(self) -> dict[str, Any]:
        return self.game_state.snapshot()

    def search_local_mod_database(self, query: str, item_class: str | None = None) -> dict[str, Any]:
        query_lower = query.casefold()
        matches = []
        for stat in self.mod_database.stats:
            haystack = " ".join([stat.id, stat.canonical_name, *stat.patterns]).casefold()
            if query_lower not in haystack:
                continue
            if item_class and stat.item_classes and item_class not in stat.item_classes:
                continue
            matches.append(
                {
                    "id": stat.id,
                    "canonical_name": stat.canonical_name,
                    "trade_stat_id": stat.trade_stat_id,
                    "patterns": stat.patterns,
                    "source": stat.source,
                    "is_desecrated": stat.is_desecrated,
                }
            )
        return {"matches": matches[:25]}

    def explain_item_modifier(self, modifier: dict[str, Any]) -> dict[str, Any]:
        return {
            "modifier": modifier,
            "note": "Explicacion local limitada: no se inventan mecanicas ni precios.",
        }

    def compare_items(self, first_item: dict[str, Any], second_item: dict[str, Any]) -> dict[str, Any]:
        return {
            "first_item": first_item,
            "second_item": second_item,
            "warning": "Comparacion numerica basica pendiente de perfil de build.",
        }

    def get_current_build(self) -> dict[str, Any]:
        return {"current_build": self.game_state.snapshot().get("current_build")}

    def get_clanker_settings(self) -> dict[str, Any]:
        return {"settings": self.settings}

    def show_overlay_notification(self, title: str, message: str) -> dict[str, Any]:
        payload = {"title": title, "message": message}
        if self.event_bus is not None:
            self.event_bus.publish("overlay_notification", payload)
        return {"shown": True, **payload}

    def show_item_card(self, item: dict[str, Any]) -> dict[str, Any]:
        if self.event_bus is not None:
            self.event_bus.publish("item_detected", {"item": item})
        return {"shown": True}
