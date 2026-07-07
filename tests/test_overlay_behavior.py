from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from poe2_assistant.core.app_state import AppState
from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.overlay.currency_widget import CurrencyWidget
from poe2_assistant.overlay.global_hotkeys import GlobalHotkeyManager, parse_hotkey
from poe2_assistant.overlay.overlay_controller import OverlayController
from poe2_assistant.overlay.overlay_window import OverlayWindow


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


class DummySignal:
    def __init__(self) -> None:
        self.handlers = []

    def connect(self, handler) -> None:
        self.handlers.append(handler)

    def emit(self, *args) -> None:
        for handler in list(self.handlers):
            handler(*args)


class FakeHotkeys:
    def __init__(self) -> None:
        self.activated = DummySignal()
        self.registration_failed = DummySignal()
        self.started = False
        self.stopped = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


class DummyConversation:
    def __init__(self) -> None:
        self.messages = []

    def send_user_message(self, message: str) -> None:
        self.messages.append(message)


class DummyItemService:
    def __init__(self, state: AppState) -> None:
        self.state = state
        self.called = False

    def scan_current_clipboard(self):
        self.called = True
        report = {"item": {"name": "Test Item", "base_type": "Test Base"}}
        self.state.set_last_item(report)
        return report


class DummySettingsStore:
    def __init__(self) -> None:
        self.saved = None

    def save(self, settings) -> None:
        self.saved = settings.copy()


class DummyCapture:
    def target(self) -> dict[str, int]:
        return {"left": 0, "top": 0, "width": 1920, "height": 1080}


class DummyCurrencyService:
    def __init__(self) -> None:
        self.scans = 0

    def target(self) -> dict[str, int]:
        return DummyCapture().target()

    def scan_once(self):
        self.scans += 1
        return None


def _settings() -> dict:
    return {
        "overlay": {
            "visible": True,
            "locked": True,
            "opacity": 0.9,
            "monitor": 1,
            "scale": 1.0,
            "exclude_from_capture": True,
            "position": {"x": None, "y": None},
            "size": {"width": 760, "height": 620},
            "hotkeys": {
                "toggle_visibility": "shift+space",
                "toggle_lock": "f8",
                "toggle_chat": "f10",
                "scan_item": "f11",
                "toggle_capture_mode": "ctrl+shift+f12",
            },
        }
    }


def _controller(monkeypatch, capture_callback=None):
    app = _app()
    callback = capture_callback or (lambda widget, enabled: True)
    monkeypatch.setattr(
        "poe2_assistant.overlay.overlay_window.set_excluded_from_capture",
        callback,
    )
    window = OverlayWindow()
    state = AppState()
    bus = EventBus()
    item_service = DummyItemService(state)
    settings = _settings()
    store = DummySettingsStore()
    currency_service = DummyCurrencyService()
    controller = OverlayController(
        app=app,
        window=window,
        app_state=state,
        event_bus=bus,
        conversation=DummyConversation(),
        item_service=item_service,  # type: ignore[arg-type]
        settings=settings,
        currency_service=currency_service,  # type: ignore[arg-type]
        settings_store=store,  # type: ignore[arg-type]
        hotkey_manager=FakeHotkeys(),  # type: ignore[arg-type]
    )
    window.show_overlay()
    app.processEvents()
    return controller, window, state, item_service, store, currency_service


def test_shift_space_hides_and_shows_overlay(monkeypatch) -> None:
    controller, window, *_ = _controller(monkeypatch)

    controller.handle_hotkey("toggle_visibility")
    assert not window.overlay_visible
    assert not window.isVisible()

    controller.handle_hotkey("toggle_visibility")
    assert window.overlay_visible
    assert window.isVisible()
    assert bool(window.windowFlags() & Qt.WindowStaysOnTopHint)


def test_toggle_visibility_while_hidden_preserves_locked(monkeypatch) -> None:
    controller, window, *_ = _controller(monkeypatch)
    window.set_locked(False)

    controller.handle_hotkey("toggle_visibility")
    controller.handle_hotkey("toggle_visibility")

    assert window.overlay_visible
    assert window.locked is False


def test_f8_locks_and_unlocks_even_without_focus(monkeypatch) -> None:
    controller, window, *_ = _controller(monkeypatch)

    controller.handle_hotkey("toggle_lock")
    assert window.locked is False
    assert not window.testAttribute(Qt.WA_TransparentForMouseEvents)

    controller.handle_hotkey("toggle_lock")
    assert window.locked is True
    assert window.testAttribute(Qt.WA_TransparentForMouseEvents)


def test_f10_toggles_chat(monkeypatch) -> None:
    controller, window, *_ = _controller(monkeypatch)
    initial = window.chat_panel.isVisible()

    controller.handle_hotkey("toggle_chat")

    assert window.chat_panel.isVisible() is (not initial)


def test_f11_scans_clipboard(monkeypatch) -> None:
    controller, _window, state, item_service, *_ = _controller(monkeypatch)

    controller.handle_hotkey("scan_item")

    assert item_service.called is True
    assert state.snapshot()["last_item"]["item"]["name"] == "Test Item"


def test_ctrl_shift_f12_toggles_capture_mode(monkeypatch) -> None:
    calls = []
    app = _app()
    controller, window, *_rest, store, _currency = _controller(
        monkeypatch,
        capture_callback=lambda widget, enabled: calls.append(enabled) or True,
    )

    controller.handle_hotkey("toggle_capture_mode")
    app.processEvents()

    assert window.capture_exclusion_requested is False
    assert calls[-1] is False
    assert store.saved["overlay"]["exclude_from_capture"] is False

    controller.handle_hotkey("toggle_capture_mode")
    app.processEvents()

    assert window.capture_exclusion_requested is True
    assert calls[-1] is True
    assert store.saved["overlay"]["exclude_from_capture"] is True


def test_close_clanker_stops_runtime_and_clears_capture(monkeypatch) -> None:
    calls = []
    controller, window, *_rest = _controller(
        monkeypatch,
        capture_callback=lambda widget, enabled: calls.append(enabled) or True,
    )

    controller.close_clanker()

    assert controller.hotkey_manager.stopped is True
    assert controller.currency_thread is None
    assert window.capture_exclusion_active is False
    assert calls[-1] is False


def test_hotkeys_released_on_stop(monkeypatch) -> None:
    controller, *_ = _controller(monkeypatch)
    fake = controller.hotkey_manager

    controller.stop()

    assert fake.stopped is True


def test_currency_worker_can_start_and_stop(monkeypatch) -> None:
    controller, *_ = _controller(monkeypatch)

    controller._start_currency_worker()
    assert controller.currency_timer is not None

    controller._stop_currency_worker()
    assert controller.currency_timer is None
    assert controller.currency_thread is None
    assert controller.currency_worker is None


def test_capture_exclusion_reapplied_when_shown(monkeypatch) -> None:
    calls = []
    app = _app()
    monkeypatch.setattr(
        "poe2_assistant.overlay.overlay_window.set_excluded_from_capture",
        lambda widget, enabled: calls.append(enabled) or True,
    )
    window = OverlayWindow()
    window.hide_overlay()
    window.show_overlay()
    app.processEvents()

    assert calls
    assert window.capture_exclusion_active is True


def test_drag_move_persists_position(monkeypatch) -> None:
    controller, window, *_rest, store, _assistant = _controller(monkeypatch)
    window.set_locked(False)
    window.move_clamped(QPoint(50, 60))
    controller._persist_overlay_settings()

    position = store.saved["overlay"]["position"]
    assert position["x"] == window.x()
    assert position["y"] == window.y()


def test_invalid_position_recovers_to_screen(monkeypatch) -> None:
    controller, window, *_ = _controller(monkeypatch)
    controller.settings["overlay"]["position"] = {"x": -999999, "y": -999999}

    controller._apply_initial_geometry()

    assert window.x() > -999999
    assert window.y() > -999999


def test_overlay_intersection_does_not_modify_currency_state(monkeypatch) -> None:
    controller, window, state, _scanner, _store, _observer = _controller(monkeypatch)
    expected = {
        "exalted_orb": 100,
        "chaos_orb": 200,
        "divine_orb": 5,
        "mirror_of_kalandra": 0,
    }
    state.update_currencies(expected)
    window.capture_exclusion_active = False
    controller.capture_zone_rects = [window.frameGeometry()]

    blocked = controller._evaluate_overlay_capture_guard()

    assert blocked is True
    assert state.snapshot()["currencies"] == expected


def test_currency_widget_distinguishes_missing_and_zero() -> None:
    _app()
    widget = CurrencyWidget()

    widget.update_currencies({"chaos_orb": 0})

    assert "Chaos Orb: 0" in widget.rows["chaos_orb"].text()
    assert "Divine Orb: —" in widget.rows["divine_orb"].text()


def test_overlay_hidden_visible_and_moved_do_not_change_currencies(monkeypatch) -> None:
    controller, window, state, *_ = _controller(monkeypatch)
    expected = {
        "exalted_orb": 100,
        "chaos_orb": 200,
        "divine_orb": 5,
        "mirror_of_kalandra": 0,
    }
    state.update_currencies(expected)

    controller.handle_hotkey("toggle_visibility")
    controller.handle_hotkey("toggle_visibility")
    window.set_locked(False)
    window.move_clamped(QPoint(70, 80))

    assert state.snapshot()["currencies"] == expected


def test_parse_hotkey_and_mock_registration() -> None:
    parsed = parse_hotkey("shift+space")
    assert parsed.vk == 0x20
    assert parse_hotkey("ctrl+shift+f12").vk == 0x7B

    registered = []
    unregistered = []
    manager = GlobalHotkeyManager(
        {"toggle_visibility": "shift+space", "toggle_lock": "f8"},
        enabled=True,
        registrar=lambda hotkey_id, modifiers, vk: registered.append((hotkey_id, modifiers, vk)) or True,
        unregistrar=lambda hotkey_id: unregistered.append(hotkey_id),
    )
    manager.start()
    manager.stop()

    assert len(registered) == 2
    assert unregistered == [1, 2]
