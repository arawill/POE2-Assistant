"""Small thread-safe event bus independent from Qt."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


EventHandler = Callable[["Event"], None]


@dataclass(frozen=True)
class Event:
    name: str
    payload: Any = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "payload": self.payload,
            "created_at": self.created_at,
        }


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = {}
        self._lock = threading.RLock()
        self._logger = logging.getLogger(__name__)

    def subscribe(self, event_name: str, handler: EventHandler) -> Callable[[], None]:
        with self._lock:
            self._handlers.setdefault(event_name, []).append(handler)

        def unsubscribe() -> None:
            self.unsubscribe(event_name, handler)

        return unsubscribe

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        with self._lock:
            handlers = self._handlers.get(event_name, [])
            self._handlers[event_name] = [item for item in handlers if item is not handler]

    def publish(self, event_name: str, payload: Any = None) -> Event:
        event = Event(name=event_name, payload=payload)
        with self._lock:
            handlers = list(self._handlers.get(event_name, []))
            handlers.extend(self._handlers.get("*", []))

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                self._logger.exception("Event handler failed for %s", event_name)
        return event
