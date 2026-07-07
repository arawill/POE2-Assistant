"""Small thread-safe state shared by Clanker UI and AI."""

from __future__ import annotations

import copy
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AppState:
    """Passive state store.

    The state never captures the screen, reads the clipboard, runs OCR, opens UI,
    or calls AI. It only stores exact results produced elsewhere.
    """

    def __init__(self, max_item_history: int = 50) -> None:
        self._lock = threading.RLock()
        self._state: dict[str, Any] = {
            "currencies": {},
            "last_currency_update": None,
            "last_valid_currency_scan": None,
            "last_item": None,
            "item_history": deque(maxlen=max_item_history),
            "currency_status": "idle",
            "currency_context_valid": None,
            "currency_scan_blocked": None,
            "item_status": "idle",
            "overlay_visible": True,
            "overlay_locked": True,
            "overlay_interactive": False,
            "overlay_capture_excluded": False,
            "ai_status": "disabled",
            "assistant_status": "idle",
            "conversation_status": "idle",
            "voice_status": "disabled",
            "current_build": None,
            "errors": [],
        }

    def update_currencies(self, result: dict[str, int]) -> None:
        with self._lock:
            exact = dict(result)
            self._state["currencies"] = exact
            self._state["last_currency_update"] = _now_iso()
            self._state["last_valid_currency_scan"] = {
                "scanned_at": self._state["last_currency_update"],
                "currencies": exact,
            }
            self._state["currency_status"] = "ok"

    def set_last_item(self, report: dict[str, Any]) -> None:
        with self._lock:
            payload = copy.deepcopy(report)
            self._state["last_item"] = payload
            self._state["item_status"] = "ok"
            self._state["item_history"].append(
                {
                    "scanned_at": _now_iso(),
                    "item": payload,
                }
            )

    def set_currency_status(self, status: str) -> None:
        with self._lock:
            self._state["currency_status"] = status

    def set_item_status(self, status: str) -> None:
        with self._lock:
            self._state["item_status"] = status

    def set_ai_status(self, status: str) -> None:
        with self._lock:
            self._state["ai_status"] = status
            self._state["assistant_status"] = status

    def set_assistant_status(self, status: str) -> None:
        self.set_ai_status(status)

    def set_conversation_status(self, status: str) -> None:
        with self._lock:
            self._state["conversation_status"] = status

    def set_currency_context_valid(self, is_valid: bool, details: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._state["currency_context_valid"] = {
                "is_valid": bool(is_valid),
                "updated_at": _now_iso(),
                "details": details or {},
            }
            self._state["currency_status"] = "leyendo" if is_valid else "currency tab no detectada"

    def set_currency_scan_status(
        self,
        status: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            self._state["currency_status"] = status
            self._state["currency_scan_blocked"] = {
                "status": status,
                "updated_at": _now_iso(),
                "details": details or {},
            }

    def set_voice_status(self, status: str) -> None:
        with self._lock:
            self._state["voice_status"] = status

    def set_current_build(self, build: dict[str, Any] | None) -> None:
        with self._lock:
            self._state["current_build"] = copy.deepcopy(build)

    def set_overlay_state(
        self,
        *,
        visible: bool,
        locked: bool,
        interactive: bool,
        capture_excluded: bool | None = None,
    ) -> None:
        with self._lock:
            self._state["overlay_visible"] = bool(visible)
            self._state["overlay_locked"] = bool(locked)
            self._state["overlay_interactive"] = bool(interactive)
            if capture_excluded is not None:
                self._state["overlay_capture_excluded"] = bool(capture_excluded)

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
