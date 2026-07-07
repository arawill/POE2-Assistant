import json
import threading

from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.core.game_state import GameStateStore
from poe2_assistant.core.settings import DEFAULT_SETTINGS, SettingsStore


def test_event_bus_publishes_events() -> None:
    bus = EventBus()
    seen = []
    bus.subscribe("currency_updated", lambda event: seen.append(event.payload))

    bus.publish("currency_updated", {"chaos_orb": 10})

    assert seen == [{"chaos_orb": 10}]


def test_game_state_store_thread_safe_snapshot() -> None:
    state = GameStateStore()

    def worker(value: int) -> None:
        state.update_currencies({"chaos_orb": value})

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    snapshot = state.snapshot()
    assert "currencies" in snapshot
    assert snapshot["last_valid_currency_scan"] is not None


def test_settings_store_recovers_corrupt_json(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{bad json", encoding="utf-8")

    settings = SettingsStore(path).load()

    assert settings["assistant_name"] == DEFAULT_SETTINGS["assistant_name"]
    assert json.loads(path.read_text(encoding="utf-8"))["assistant_name"] == "Clanker"
