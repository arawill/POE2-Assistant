from __future__ import annotations

import threading

import numpy as np

from poe2_assistant.assistant_live import AssistantLive
from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.core.game_state import GameStateStore


class FakeReader:
    def __init__(self) -> None:
        self.called = False

    def scan_image(self, *args, **kwargs):
        self.called = True
        return {"chaos_orb": 0}


def test_overlay_contaminated_scan_does_not_update_currencies() -> None:
    state = GameStateStore()
    state.update_currencies({"chaos_orb": 7})
    bus = EventBus()
    events = []
    bus.subscribe("currency_scan_skipped", lambda event: events.append(event.payload))
    reader = FakeReader()

    assistant = AssistantLive.__new__(AssistantLive)
    assistant.reader = reader
    assistant._control_lock = threading.RLock()
    assistant.currency_paused_until = 0.0
    assistant.currency_pause_reason = None
    assistant.currency_blocked_reason = "overlay_intersects_currency_zones"
    assistant.last_currency_scan_at = 0.0
    assistant.currency_scan_interval = 1.5
    assistant.game_state = state
    assistant.event_bus = bus
    assistant.console_output = False
    assistant.last_currency_skip_reason = None
    assistant.last_currency_status = ""
    assistant.last_currency_status_at = 0.0

    assistant._tick_currencies(np.zeros((2, 2, 3), dtype=np.uint8))

    assert reader.called is False
    assert state.snapshot()["currencies"] == {"chaos_orb": 7}
    assert events == [{"reason": "overlay_intersects_currency_zones"}]
