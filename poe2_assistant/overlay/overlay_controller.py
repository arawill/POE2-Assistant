"""Controller wiring overlay, state, sensors, chat, and clipboard item scans."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QRect, QSize, QTimer, Signal
from PySide6.QtWidgets import QApplication

from poe2_assistant.ai.conversation_service import ConversationService
from poe2_assistant.assistant_live import AssistantLive
from poe2_assistant.core.event_bus import Event, EventBus
from poe2_assistant.core.game_state import GameStateStore
from poe2_assistant.core.settings import SettingsStore
from poe2_assistant.item_clipboard_reader import read_current_clipboard, require_valid_clipboard_item
from poe2_assistant.item_report_printer import write_clipboard_item_summary
from poe2_assistant.item_scanner import ItemScanner

from .geometry import any_intersection, choose_safe_position, clamp_rect_to_screens, is_rect_on_any_screen, load_capture_zone_rects
from .global_hotkeys import GlobalHotkeyManager
from .overlay_window import OverlayWindow


LOGGER = logging.getLogger(__name__)


class SensorThread(threading.Thread):
    def __init__(self, assistant: AssistantLive, interval: float = 0.2) -> None:
        super().__init__(daemon=True)
        self.assistant = assistant
        self.interval = interval
        self._stop_event = threading.Event()

    def run(self) -> None:
        self.assistant.start()
        while not self._stop_event.is_set():
            started = time.perf_counter()
            try:
                self.assistant.tick()
            except Exception as exc:
                if self.assistant.game_state is not None:
                    self.assistant.game_state.add_error(str(exc), {"component": "sensor_thread"})
                self.assistant._publish("error", {"message": str(exc), "component": "sensor_thread"})
                time.sleep(2.0)
            elapsed = time.perf_counter() - started
            time.sleep(max(0.0, self.interval - elapsed))
        self.assistant.stop()

    def stop(self) -> None:
        self._stop_event.set()


class OverlayEventBridge(QObject):
    notification = Signal(str, str)
    chat_message = Signal(str, str)
    error = Signal(str)


class OverlayController:
    def __init__(
        self,
        app: QApplication,
        window: OverlayWindow,
        game_state: GameStateStore,
        event_bus: EventBus,
        conversation: ConversationService,
        item_scanner: ItemScanner,
        settings: dict[str, Any],
        assistant: AssistantLive | None = None,
        settings_store: SettingsStore | None = None,
        hotkey_manager: GlobalHotkeyManager | None = None,
    ) -> None:
        self.app = app
        self.window = window
        self.game_state = game_state
        self.event_bus = event_bus
        self.conversation = conversation
        self.item_scanner = item_scanner
        self.settings = settings
        self.settings_store = settings_store
        self.assistant = assistant
        self.sensor_thread: SensorThread | None = None
        self.bridge = OverlayEventBridge()
        self.capture_zone_rects: list[QRect] = []
        self._last_overlay_blocked = False
        self._stopped = False

        overlay_settings = self._overlay_settings()
        self.hotkey_manager = hotkey_manager or GlobalHotkeyManager(
            dict(overlay_settings.get("hotkeys", {}))
        )

        self.refresh_timer = QTimer()
        self.refresh_timer.setInterval(500)
        self.refresh_timer.timeout.connect(self.refresh)

        self.resume_timer = QTimer()
        self.resume_timer.setSingleShot(True)
        self.resume_timer.setInterval(450)
        self.resume_timer.timeout.connect(self._after_overlay_transition)

        self.window.chat_panel.send_message.connect(self.send_chat_message)
        self.window.chat_panel.toggle_mute.connect(self.toggle_voice_reserved)
        self.window.shortcut_visibility.activated.connect(self.toggle_overlay_visibility)
        self.window.shortcut_lock.activated.connect(self.toggle_lock)
        self.window.shortcut_chat.activated.connect(self.toggle_chat)
        self.window.shortcut_item.activated.connect(self.scan_copied_item)
        self.window.shortcut_escape.activated.connect(self.close_interactive_panel)
        self.window.overlay_state_changed.connect(self._sync_overlay_state)
        self.window.transition_started.connect(self._on_overlay_transition_started)
        self.window.transition_finished.connect(self._on_overlay_transition_finished)

        self.hotkey_manager.activated.connect(self.handle_hotkey)
        self.hotkey_manager.registration_failed.connect(self._on_hotkey_registration_failed)

        self.bridge.notification.connect(self.window.notification_widget.show_notification)
        self.bridge.chat_message.connect(self.window.chat_panel.add_message)
        self.bridge.error.connect(lambda text: self.window.notification_widget.show_notification("Error", text))

        self.event_bus.subscribe("overlay_notification", self._on_event)
        self.event_bus.subscribe("conversation_message", self._on_event)
        self.event_bus.subscribe("item_detected", self._on_event)
        self.event_bus.subscribe("currency_context_changed", self._on_event)
        self.event_bus.subscribe("currency_scan_skipped", self._on_event)
        self.event_bus.subscribe("error", self._on_event)
        self.app.aboutToQuit.connect(self.stop)

    def start(self) -> int:
        self.app.setQuitOnLastWindowClosed(False)
        self._load_capture_zones()
        self._apply_initial_geometry()
        self._sync_overlay_state()
        if bool(self._overlay_settings().get("visible", True)):
            self.window.show_overlay()
            self.window.notification_widget.show_notification(
                "Clanker visible",
                "Shift + Espacio para ocultar",
            )
        else:
            self.window.hide_overlay()
        self._evaluate_overlay_capture_guard()
        self.hotkey_manager.start()
        self.refresh_timer.start()
        if self.assistant is not None:
            self.sensor_thread = SensorThread(self.assistant, interval=self.assistant.interval)
            self.sensor_thread.start()
        return self.app.exec()

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._persist_overlay_settings()
        self.hotkey_manager.stop()
        if self.sensor_thread is not None:
            self.sensor_thread.stop()
            self.sensor_thread.join(timeout=2.0)
        self.refresh_timer.stop()
        self.resume_timer.stop()

    def refresh(self) -> None:
        self.window.update_from_state(self.game_state.snapshot())
        self._evaluate_overlay_capture_guard()

    def handle_hotkey(self, action: str) -> None:
        if action == "toggle_visibility":
            self.toggle_overlay_visibility()
        elif action == "toggle_lock":
            self.toggle_lock()
        elif action == "toggle_chat":
            self.toggle_chat()
        elif action == "scan_item":
            self.scan_copied_item()

    def toggle_overlay_visibility(self) -> None:
        was_visible = self.window.overlay_visible and self.window.isVisible()
        visible = self.window.toggle_overlay_visibility()
        self._sync_overlay_state()
        self._persist_overlay_settings()
        if visible and not was_visible:
            self.window.notification_widget.show_notification(
                "Clanker visible",
                "Shift + Espacio para ocultar",
            )
            self.window.apply_capture_exclusion()
            self._evaluate_overlay_capture_guard()
        elif not visible:
            if self.assistant is not None:
                self.assistant.set_currency_scan_blocked(False)
                self.assistant.force_next_currency_scan()
        self._pause_currency_for_transition()

    def toggle_lock(self) -> None:
        self.window.set_locked(not self.window.locked)
        self._sync_overlay_state()
        self._persist_overlay_settings()
        state = "bloqueado" if self.window.locked else "interactivo"
        self.event_bus.publish("overlay_notification", {"title": "Overlay", "message": state})
        self._evaluate_overlay_capture_guard()

    def toggle_chat(self) -> None:
        self.window.toggle_chat()
        self._persist_overlay_settings()

    def toggle_voice_reserved(self) -> None:
        self.event_bus.publish(
            "overlay_notification",
            {"title": "Voz", "message": "F9 reservado. Voz no activa en esta iteracion."},
        )

    def close_interactive_panel(self) -> None:
        if self.window.chat_panel.isVisible():
            self.window.chat_panel.hide()

    def send_chat_message(self, message: str) -> None:
        self.conversation.send_user_message(message)

    def scan_copied_item(self) -> None:
        try:
            clipboard_item = require_valid_clipboard_item(read_current_clipboard())
            report = self.item_scanner.scan_clipboard_text(
                clipboard_item,
                output_path="item_report.json",
                raw_output_path="copied_item.txt",
            )
            self.game_state.set_last_item(report)
            write_clipboard_item_summary(
                report,
                summary_path="item_summary.txt",
                output_path="item_report.json",
                raw_output_path="copied_item.txt",
            )
            self.event_bus.publish("item_detected", report)
            self.event_bus.publish(
                "overlay_notification",
                {"title": "Item copiado", "message": _item_title(report)},
            )
        except Exception as exc:
            self.game_state.add_error(str(exc), {"component": "clipboard_item"})
            self.event_bus.publish("error", {"message": str(exc), "component": "clipboard_item"})

    def _load_capture_zones(self) -> None:
        target: dict[str, int] | None = None
        if self.assistant is not None:
            try:
                target = self.assistant.capture.target()
            except Exception:
                target = None
        self.capture_zone_rects = load_capture_zone_rects("data/zones.json", capture_target=target)

    def _apply_initial_geometry(self) -> None:
        overlay_settings = self._overlay_settings()
        size_payload = overlay_settings.get("size", {})
        width = int(size_payload.get("width") or self.window.width()) if isinstance(size_payload, dict) else self.window.width()
        height = int(size_payload.get("height") or self.window.height()) if isinstance(size_payload, dict) else self.window.height()
        self.window.resize(max(320, width), max(240, height))

        position = overlay_settings.get("position", {})
        x = position.get("x") if isinstance(position, dict) else None
        y = position.get("y") if isinstance(position, dict) else None
        if isinstance(x, int) and isinstance(y, int):
            rect = QRect(x, y, self.window.width(), self.window.height())
            if is_rect_on_any_screen(rect):
                self.window.setGeometry(clamp_rect_to_screens(rect))
                return

        point = choose_safe_position(
            QSize(self.window.width(), self.window.height()),
            int(overlay_settings.get("monitor", 1) or 1),
            self.capture_zone_rects,
        )
        rect = QRect(point, self.window.size())
        if any_intersection(rect, self.capture_zone_rects):
            self.window.chat_panel.hide()
            self.window.item_card.hide()
            self.window.resize(420, 420)
            point = choose_safe_position(
                QSize(self.window.width(), self.window.height()),
                int(overlay_settings.get("monitor", 1) or 1),
                self.capture_zone_rects,
            )
        self.window.move_clamped(point)

    def _sync_overlay_state(self) -> None:
        self.game_state.set_overlay_state(
            visible=self.window.overlay_visible and self.window.isVisible(),
            locked=self.window.locked,
            interactive=self.window.interactive,
            capture_excluded=self.window.capture_exclusion_active,
        )

    def _evaluate_overlay_capture_guard(self) -> bool:
        visible = self.window.overlay_visible and self.window.isVisible()
        intersects = visible and any_intersection(self.window.frameGeometry(), self.capture_zone_rects)
        blocked = bool(intersects and not self.window.capture_exclusion_active)
        if self.assistant is not None and blocked != self._last_overlay_blocked:
            reason = "overlay_intersects_currency_zones" if blocked else None
            self.assistant.set_currency_scan_blocked(blocked, reason)
            if blocked:
                self.event_bus.publish("currency_scan_skipped", {"reason": reason})
        self._last_overlay_blocked = blocked
        if blocked:
            self.game_state.set_currency_scan_status(
                "overlay interfiriendo",
                {"reason": "overlay_intersects_currency_zones"},
            )
        return blocked

    def _pause_currency_for_transition(self) -> None:
        if self.assistant is not None:
            self.assistant.pause_currency_scan(0.45, "overlay_transition")
        self.resume_timer.start()

    def _after_overlay_transition(self) -> None:
        self.window.apply_capture_exclusion()
        self._sync_overlay_state()
        blocked = self._evaluate_overlay_capture_guard()
        if self.assistant is not None and not blocked:
            self.assistant.force_next_currency_scan()

    def _on_overlay_transition_started(self, reason: str) -> None:
        if self.assistant is not None:
            self.assistant.pause_currency_scan(0.5, f"overlay_{reason}")

    def _on_overlay_transition_finished(self, reason: str) -> None:
        self._persist_overlay_settings()
        self._pause_currency_for_transition()

    def _persist_overlay_settings(self) -> None:
        overlay_settings = self._overlay_settings()
        overlay_settings["visible"] = bool(self.window.overlay_visible)
        overlay_settings["locked"] = bool(self.window.locked)
        overlay_settings["exclude_from_capture"] = bool(self.window.capture_exclusion_requested)
        overlay_settings["position"] = {
            "x": int(self.window.x()),
            "y": int(self.window.y()),
        }
        overlay_settings["size"] = {
            "width": int(self.window.width()),
            "height": int(self.window.height()),
        }
        if self.settings_store is not None:
            self.settings_store.save(self.settings)

    def _overlay_settings(self) -> dict[str, Any]:
        overlay_settings = self.settings.setdefault("overlay", {})
        if not isinstance(overlay_settings, dict):
            overlay_settings = {}
            self.settings["overlay"] = overlay_settings
        return overlay_settings

    def _on_hotkey_registration_failed(self, action: str, message: str) -> None:
        self.game_state.add_error(message, {"component": "hotkeys", "action": action})
        self.event_bus.publish("error", {"message": message, "component": "hotkeys"})

    def _on_event(self, event: Event) -> None:
        payload = event.payload if isinstance(event.payload, dict) else {}
        if event.name == "conversation_message":
            self.bridge.chat_message.emit(str(payload.get("role", "clanker")), str(payload.get("content", "")))
        elif event.name == "overlay_notification":
            self.bridge.notification.emit(str(payload.get("title", "Clanker")), str(payload.get("message", "")))
        elif event.name == "item_detected":
            self.bridge.notification.emit("Item copiado", _item_title(payload))
        elif event.name == "currency_context_changed":
            if payload.get("is_valid"):
                self.bridge.notification.emit("Currency", "Currency tab detectada")
        elif event.name == "currency_scan_skipped":
            if payload.get("reason") == "overlay_intersects_currency_zones":
                self.bridge.notification.emit("OCR pausado", "Overlay sobre zona de currency")
        elif event.name == "error":
            self.bridge.error.emit(str(payload.get("message", "Error desconocido")))


def _item_title(report: dict[str, Any]) -> str:
    item = report.get("item", {}) if isinstance(report, dict) else {}
    if not isinstance(item, dict):
        return "Item detectado"
    return str(item.get("name") or item.get("base_type") or "Item detectado")
