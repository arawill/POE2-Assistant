"""Controller wiring overlay, state, sensors, chat, and clipboard item scans."""

from __future__ import annotations

import logging
import threading
from collections import deque
from typing import Any

from PySide6.QtCore import QObject, QRect, QSize, QTimer, Qt, Signal
from PySide6.QtWidgets import QApplication

from poe2_assistant.ai.conversation_service import ConversationService
from poe2_assistant.core.app_state import AppState
from poe2_assistant.core.event_bus import Event, EventBus
from poe2_assistant.core.settings import SettingsStore
from poe2_assistant.services.currency_service import CurrencyService
from poe2_assistant.services.item_service import ItemService

from .geometry import any_intersection, choose_safe_position, clamp_rect_to_screens, is_rect_on_any_screen, load_capture_zone_rects
from .global_hotkeys import GlobalHotkeyManager
from .overlay_window import OverlayWindow


LOGGER = logging.getLogger(__name__)


class OverlayEventBridge(QObject):
    notification = Signal(str, str)
    chat_message = Signal(str, str)
    error = Signal(str)


class OverlayController:
    def __init__(
        self,
        app: QApplication,
        window: OverlayWindow,
        app_state: AppState,
        event_bus: EventBus,
        conversation: ConversationService,
        item_service: ItemService,
        settings: dict[str, Any],
        currency_service: CurrencyService | None = None,
        settings_store: SettingsStore | None = None,
        hotkey_manager: GlobalHotkeyManager | None = None,
    ) -> None:
        self.app = app
        self.window = window
        self.app_state = app_state
        self.event_bus = event_bus
        self.conversation = conversation
        self.item_service = item_service
        self.settings = settings
        self.settings_store = settings_store
        self.currency_service = currency_service
        self.currency_timer: QTimer | None = None
        self.currency_thread: threading.Thread | None = None
        self.currency_worker: object | None = None
        self._currency_lock = threading.Lock()
        self._currency_pending: deque[tuple[str, Any]] = deque()
        self._currency_running = False
        self._currency_stop = threading.Event()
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
        self.window.item_card.ask_clanker_requested.connect(self.prepare_item_question)
        self.window.shortcut_visibility.activated.connect(self.toggle_overlay_visibility)
        self.window.shortcut_lock.activated.connect(self.toggle_lock)
        self.window.shortcut_chat.activated.connect(self.toggle_chat)
        self.window.shortcut_item.activated.connect(self.scan_copied_item)
        self.window.shortcut_capture_mode.activated.connect(self.toggle_capture_mode)
        self.window.shortcut_escape.activated.connect(self.close_interactive_panel)
        self.window.capture_mode_toggle_requested.connect(self.toggle_capture_mode)
        self.window.close_requested.connect(self.close_clanker)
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
        self._start_currency_worker()
        return self.app.exec()

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._persist_overlay_settings()
        self.window.clear_capture_exclusion()
        self.hotkey_manager.stop()
        self._stop_currency_worker()
        self.refresh_timer.stop()
        self.resume_timer.stop()

    def refresh(self) -> None:
        try:
            self._drain_currency_events()
            self.window.update_from_state(self.app_state.snapshot())
            self._evaluate_overlay_capture_guard()
        except Exception as exc:
            LOGGER.exception("overlay_refresh_failed")
            self.app_state.add_error(str(exc), {"component": "overlay_refresh"})
            self.bridge.error.emit(f"Overlay refresh fallo: {exc}")
            self.refresh_timer.stop()

    def handle_hotkey(self, action: str) -> None:
        if action == "toggle_visibility":
            self.toggle_overlay_visibility()
        elif action == "toggle_lock":
            self.toggle_lock()
        elif action == "toggle_chat":
            self.toggle_chat()
        elif action == "scan_item":
            self.scan_copied_item()
        elif action == "toggle_capture_mode":
            self.toggle_capture_mode()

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
        self._schedule_overlay_transition_refresh()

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

    def toggle_capture_mode(self) -> None:
        enabled = not self.window.capture_exclusion_requested
        self.window.set_capture_exclusion_requested(enabled)
        self._sync_overlay_state()
        self._persist_overlay_settings()
        if enabled:
            self.event_bus.publish(
                "overlay_notification",
                {
                    "title": "Modo privado activado",
                    "message": "Clanker no aparecera en capturas compatibles.",
                },
            )
        else:
            self.event_bus.publish(
                "overlay_notification",
                {
                    "title": "Modo retransmision activado",
                    "message": "Clanker sera visible en Discord y OBS.",
                },
            )
        self._evaluate_overlay_capture_guard()

    def toggle_voice_reserved(self) -> None:
        self.event_bus.publish(
            "overlay_notification",
            {"title": "Voz", "message": "F9 reservado. Voz no activa en esta iteracion."},
        )

    def close_interactive_panel(self) -> None:
        if self.window.chat_panel.isVisible():
            self.window.chat_panel.hide()

    def close_clanker(self) -> None:
        LOGGER.info("clanker_close_requested")
        self.stop()
        self.window.close()
        self.app.quit()

    def send_chat_message(self, message: str) -> None:
        self.conversation.send_user_message(message)

    def prepare_item_question(self, message: str) -> None:
        if not self.window.chat_panel.isVisible():
            self.window.chat_panel.show()
        self.window.chat_panel.set_draft(message)
        self._persist_overlay_settings()

    def scan_copied_item(self) -> None:
        try:
            report = self.item_service.scan_current_clipboard()
            self.event_bus.publish("item_detected", report)
            self.event_bus.publish(
                "overlay_notification",
                {"title": "Item copiado", "message": _item_title(report)},
            )
        except Exception as exc:
            self.app_state.add_error(str(exc), {"component": "clipboard_item"})
            self.event_bus.publish("error", {"message": str(exc), "component": "clipboard_item"})

    def _load_capture_zones(self) -> None:
        target: dict[str, int] | None = None
        if self.currency_service is not None:
            try:
                target = self.currency_service.target()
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
        self.app_state.set_overlay_state(
            visible=self.window.overlay_visible and self.window.isVisible(),
            locked=self.window.locked,
            interactive=self.window.interactive,
            capture_excluded=self.window.capture_exclusion_active,
        )

    def _evaluate_overlay_capture_guard(self) -> bool:
        visible = self.window.overlay_visible and self.window.isVisible()
        intersects = visible and any_intersection(self.window.frameGeometry(), self.capture_zone_rects)
        blocked = bool(intersects and not self.window.capture_exclusion_active)
        self._last_overlay_blocked = blocked
        if blocked and self.window.overlay_visible:
            self.event_bus.publish(
                "overlay_notification",
                {
                    "title": "Overlay",
                    "message": "Solapa zonas de currency; revisa exclusion de captura",
                },
            )
        return blocked

    def _start_currency_worker(self) -> None:
        if self.currency_service is None or self.currency_timer is not None:
            return
        self._currency_stop.clear()
        self.currency_timer = QTimer()
        self.currency_timer.setInterval(1500)
        self.currency_timer.timeout.connect(self._request_currency_scan)
        self.currency_timer.start()
        self._request_currency_scan()

    def _stop_currency_worker(self) -> None:
        self._currency_stop.set()
        if self.currency_timer is not None:
            self.currency_timer.stop()
            self.currency_timer.deleteLater()
            self.currency_timer = None
        thread = self.currency_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)
            if thread.is_alive():
                LOGGER.warning("currency_thread_stop_timeout")
        with self._currency_lock:
            self._currency_pending.clear()
            if thread is None or not thread.is_alive():
                self._currency_running = False
                self.currency_thread = None
        self.currency_worker = None

    def _request_currency_scan(self) -> None:
        if self.currency_service is None or self._currency_stop.is_set():
            return
        with self._currency_lock:
            if self._currency_running:
                return
            self._currency_running = True
        thread = threading.Thread(
            target=self._run_currency_scan,
            name="clanker-currency-scan",
            daemon=True,
        )
        self.currency_thread = thread
        thread.start()

    def _run_currency_scan(self) -> None:
        try:
            if self.currency_service is None:
                return
            result = self.currency_service.scan_once()
            with self._currency_lock:
                if not self._currency_stop.is_set():
                    if result is not None:
                        self._currency_pending.append(("result", dict(result)))
                    else:
                        status = str(self.currency_service.state.snapshot().get("currency_status", "idle"))
                        self._currency_pending.append(("status", status))
        except Exception as exc:
            with self._currency_lock:
                if not self._currency_stop.is_set():
                    self._currency_pending.append(("error", str(exc)))
        finally:
            with self._currency_lock:
                self._currency_running = False

    def _drain_currency_events(self) -> None:
        events: list[tuple[str, Any]] = []
        with self._currency_lock:
            while self._currency_pending:
                events.append(self._currency_pending.popleft())
            if self.currency_thread is not None and not self.currency_thread.is_alive():
                self.currency_thread = None
        for event_name, payload in events:
            if event_name == "result":
                self._on_currency_result(payload)
            elif event_name == "status":
                continue
            elif event_name == "error":
                self._on_currency_worker_error(str(payload))
            self.currency_thread = None

    def _on_currency_worker_error(self, message: str) -> None:
        LOGGER.error("currency_worker_failed: %s", message)
        self.app_state.add_error(message, {"component": "currency_worker"})
        self.event_bus.publish(
            "error",
            {"message": message, "component": "currency_worker"},
        )
        self._stop_currency_worker()

    def _on_currency_result(self, result: dict[str, int]) -> None:
        self.event_bus.publish("currency_updated", dict(result))
        self.refresh()

    def _schedule_overlay_transition_refresh(self) -> None:
        self.resume_timer.start()

    def _after_overlay_transition(self) -> None:
        self.window.apply_capture_exclusion()
        self._sync_overlay_state()
        self._evaluate_overlay_capture_guard()

    def _on_overlay_transition_started(self, reason: str) -> None:
        return

    def _on_overlay_transition_finished(self, reason: str) -> None:
        self._persist_overlay_settings()
        self._schedule_overlay_transition_refresh()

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
        self.app_state.add_error(message, {"component": "hotkeys", "action": action})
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
        elif event.name == "error":
            self.bridge.error.emit(str(payload.get("message", "Error desconocido")))


def _item_title(report: dict[str, Any]) -> str:
    item = report.get("item", {}) if isinstance(report, dict) else {}
    if not isinstance(item, dict):
        return "Item detectado"
    return str(item.get("name") or item.get("base_type") or "Item detectado")
