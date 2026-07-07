from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from poe2_assistant.core.event_bus import EventBus
from poe2_assistant.core.game_state import GameStateStore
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


class DummyScanner:
    def __init__(self) -> None:
        self.called = False

    def scan_clipboard_text(self, *args, **kwargs):
        self.called = True
        return {"item": {"name": "Test Item", "base_type": "Test Base"}}


class DummySettingsStore:
    def __init__(self) -> None:
        self.saved = None

    def save(self, settings) -> None:
        self.saved = settings.copy()


class DummyCapture:
    def target(self) -> dict[str, int]:
        return {"left": 0, "top": 0, "width": 1920, "height": 1080}


class DummyAssistant:
    interval = 0.1

    def __init__(self) -> None:
        self.capture = DummyCapture()
        self.blocked = None
        self.pauses = []
        self.forced = 0
        self.started = False
        self.stopped = False

    def set_currency_scan_blocked(self, blocked: bool, reason: str | None = None) -> None:
        self.blocked = (blocked, reason)

    def pause_currency_scan(self, duration: float = 0.5, reason: str = "overlay_transition") -> None:
        self.pauses.append((duration, reason))

    def force_next_currency_scan(self) -> None:
        self.forced += 1

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def tick(self) -> None:
        pass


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
            },
        }
    }


def _controller(monkeypatch):
    app = _app()
    monkeypatch.setattr(
        "poe2_assistant.overlay.overlay_window.set_excluded_from_capture",
        lambda widget, enabled: True,
    )
    window = OverlayWindow()
    state = GameStateStore()
    bus = EventBus()
    scanner = DummyScanner()
    settings = _settings()
    store = DummySettingsStore()
    assistant = DummyAssistant()
    controller = OverlayController(
        app=app,
        window=window,
        game_state=state,
        event_bus=bus,
        conversation=DummyConversation(),
        item_scanner=scanner,  # type: ignore[arg-type]
        settings=settings,
        assistant=assistant,  # type: ignore[arg-type]
        settings_store=store,  # type: ignore[arg-type]
        hotkey_manager=FakeHotkeys(),  # type: ignore[arg-type]
    )
    window.show_overlay()
    app.processEvents()
    return controller, window, state, scanner, store, assistant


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
    controller, _window, state, scanner, *_ = _controller(monkeypatch)
    monkeypatch.setattr("poe2_assistant.overlay.overlay_controller.read_current_clipboard", lambda: object())
    monkeypatch.setattr("poe2_assistant.overlay.overlay_controller.require_valid_clipboard_item", lambda item: item)

    controller.handle_hotkey("scan_item")

    assert scanner.called is True
    assert state.snapshot()["last_item"]["item"]["name"] == "Test Item"


def test_hotkeys_released_on_stop(monkeypatch) -> None:
    controller, *_ = _controller(monkeypatch)
    fake = controller.hotkey_manager

    controller.stop()

    assert fake.stopped is True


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


def test_overlay_intersection_blocks_currency_scan(monkeypatch) -> None:
    controller, window, _state, _scanner, _store, assistant = _controller(monkeypatch)
    window.capture_exclusion_active = False
    controller.capture_zone_rects = [window.frameGeometry()]

    blocked = controller._evaluate_overlay_capture_guard()

    assert blocked is True
    assert assistant.blocked == (True, "overlay_intersects_currency_zones")


def test_currency_widget_distinguishes_missing_and_zero() -> None:
    _app()
    widget = CurrencyWidget()

    widget.update_from_state({}, {"chaos_orb": 0})

    assert "Chaos Orb: 0" in widget.rows["chaos_orb"].text()
    assert "Divine Orb: —" in widget.rows["divine_orb"].text()


def test_parse_hotkey_and_mock_registration() -> None:
    parsed = parse_hotkey("shift+space")
    assert parsed.vk == 0x20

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
