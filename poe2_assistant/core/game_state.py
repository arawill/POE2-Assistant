"""Thread-safe central game state for Clanker."""

from __future__ import annotations

import copy
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class GameStateStore:
    def __init__(self, max_item_history: int = 50) -> None:
        self._lock = threading.RLock()
        self._max_item_history = max_item_history
        self._state: dict[str, Any] = {
            "currencies": {},
            "last_valid_currency_scan": None,
            "currency_context_valid": None,
            "last_item": None,
            "item_history": deque(maxlen=max_item_history),
            "current_character": None,
            "current_build": None,
            "assistant_status": "idle",
            "voice_status": "disabled",
            "conversation_status": "idle",
            "errors": [],
        }

    def update_currencies(self, result: dict[str, int]) -> None:
        with self._lock:
            self._state["currencies"] = dict(result)
            self._state["last_valid_currency_scan"] = {
                "scanned_at": _now_iso(),
                "currencies": dict(result),
            }

    def set_currency_context_valid(self, is_valid: bool, details: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._state["currency_context_valid"] = {
                "is_valid": bool(is_valid),
                "updated_at": _now_iso(),
                "details": details or {},
            }

    def set_last_item(self, report: dict[str, Any]) -> None:
        with self._lock:
            payload = copy.deepcopy(report)
            self._state["last_item"] = payload
            self._state["item_history"].append(
                {
                    "scanned_at": _now_iso(),
                    "item": payload,
                }
            )

    def set_current_character(self, character: dict[str, Any] | None) -> None:
        with self._lock:
            self._state["current_character"] = copy.deepcopy(character)

    def set_current_build(self, build: dict[str, Any] | None) -> None:
        with self._lock:
            self._state["current_build"] = copy.deepcopy(build)

    def set_assistant_status(self, status: str) -> None:
        with self._lock:
            self._state["assistant_status"] = status

    def set_voice_status(self, status: str) -> None:
        with self._lock:
            self._state["voice_status"] = status

    def set_conversation_status(self, status: str) -> None:
        with self._lock:
            self._state["conversation_status"] = status

    def add_error(self, message: str, context: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._state["errors"].append(
                {
                    "at": _now_iso(),
                    "message": message,
                    "context": context or {},
                }
            )

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            data = copy.deepcopy(self._state)
            data["item_history"] = list(data["item_history"])
            return data
