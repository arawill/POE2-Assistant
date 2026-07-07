from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication

from poe2_assistant.ai.tools import ClankerTools
from poe2_assistant.core.app_state import AppState
from poe2_assistant.mod_database import ModDatabase
from poe2_assistant.overlay.currency_widget import CurrencyWidget
from poe2_assistant.services.currency_service import CurrencyService


EXPECTED = {
    "exalted_orb": 123,
    "chaos_orb": 456,
    "divine_orb": 7,
    "mirror_of_kalandra": 0,
}


class MockReader:
    def __init__(self) -> None:
        self.scan_calls = []
        self.write_calls = []

    def scan_image(self, **kwargs):
        self.scan_calls.append(kwargs)
        return dict(EXPECTED)

    def write_inventory_report(self, results, output_path) -> None:
        self.write_calls.append((dict(results), str(output_path)))


class MockCapture:
    def __init__(self) -> None:
        self.image = np.zeros((4, 4, 3), dtype=np.uint8)

    def grab(self):
        return self.image

    def target(self) -> dict[str, int]:
        return {"left": 0, "top": 0, "width": 4, "height": 4}


def test_currency_service_returns_and_stores_reader_result_unchanged() -> None:
    state = AppState()
    reader = MockReader()
    service = CurrencyService(
        reader=reader,  # type: ignore[arg-type]
        capture=MockCapture(),  # type: ignore[arg-type]
        state=state,
        output_path="inventory_report.json",
        change_threshold=8.0,
    )

    result = service.scan_once()

    assert result == EXPECTED
    assert state.snapshot()["currencies"] == EXPECTED
    assert reader.write_calls == [(EXPECTED, "inventory_report.json")]


def test_currency_layers_consume_exact_same_dictionary() -> None:
    state = AppState()
    service = CurrencyService(
        reader=MockReader(),  # type: ignore[arg-type]
        capture=MockCapture(),  # type: ignore[arg-type]
        state=state,
        output_path=None,
    )
    service.scan_once()
    currencies = state.snapshot()["currencies"]

    QApplication.instance() or QApplication([])
    widget = CurrencyWidget()
    widget.update_currencies(currencies)
    tools = ClankerTools(state, ModDatabase([]), settings={})

    assert widget.rows["exalted_orb"].text() == "Exalted Orb: 123"
    assert widget.rows["chaos_orb"].text() == "Chaos Orb: 456"
    assert widget.rows["divine_orb"].text() == "Divine Orb: 7"
    assert widget.rows["mirror_of_kalandra"].text() == "Mirror of Kalandra: 0"
    assert tools.get_current_currencies() == EXPECTED


def test_first_currency_scan_does_not_invent_missing_values() -> None:
    class PartialReader(MockReader):
        def scan_image(self, **kwargs):
            return {"chaos_orb": 0}

    state = AppState()
    service = CurrencyService(
        reader=PartialReader(),  # type: ignore[arg-type]
        capture=MockCapture(),  # type: ignore[arg-type]
        state=state,
        output_path=None,
    )

    service.scan_once()

    assert state.snapshot()["currencies"] == {"chaos_orb": 0}


def test_clanker_builds_currency_service_with_assistant_live_currency_settings(monkeypatch) -> None:
    from poe2_assistant import clanker_app

    captured = {}

    class FakeInventoryReader:
        def __init__(self, **kwargs) -> None:
            captured["reader"] = kwargs

    class FakeContextValidator:
        def __init__(self, **kwargs) -> None:
            captured["context"] = kwargs

    class FakeScreenCapture:
        def __init__(self, **kwargs) -> None:
            captured["capture"] = kwargs

        def target(self) -> dict[str, int]:
            return {"left": 0, "top": 0, "width": 1920, "height": 1080}

    monkeypatch.setattr(clanker_app, "InventoryReader", FakeInventoryReader)
    monkeypatch.setattr(clanker_app, "CurrencyTabValidator", FakeContextValidator)
    monkeypatch.setattr(clanker_app, "ScreenCapture", FakeScreenCapture)
    monkeypatch.setattr(clanker_app, "is_unified_zones_file", lambda path: True)

    service = clanker_app._build_currency_service(
        monitor=1,
        region=None,
        state=AppState(),
        debug=True,
    )

    assert service is not None
    assert captured["reader"]["config_path"] == "data/zones.json"
    assert captured["reader"]["debug"] is True
    assert captured["reader"]["debug_dir"] == "debug/clanker_currency"
    assert captured["reader"]["ocr_profile"] == "fast"
    assert service.change_threshold == 8.0
    assert captured["context"]["context_config"] == "data/zones.json"
    assert captured["context"]["threshold"] == 0.80
