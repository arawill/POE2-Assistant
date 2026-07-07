"""Controller wiring overlay, state, sensors, chat, and clipboard item scans."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from poe2_assistant.ai.conversation_service import ConversationService
from poe2_assistant.core.event_bus import Event, EventBus
from poe2_assistant.core.game_state import GameStateStore
from poe2_assistant.item_clipboard_reader import read_current_clipboard, require_valid_clipboard_item
from poe2_assistant.item_report_printer import write_clipboard_item_summary
from poe2_assistant.item_scanner import ItemScanner
from poe2_assistant.assistant_live import AssistantLive

from .overlay_window import OverlayWindow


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
    ) -> None:
        self.app = app
        self.window = window
        self.game_state = game_state
        self.event_bus = event_bus
        self.conversation = conversation
        self.item_scanner = item_scanner
        self.settings = settings
        self.assistant = assistant
        self.sensor_thread: SensorThread | None = None
        self.bridge = OverlayEventBridge()

        self.refresh_timer = QTimer()
        self.refresh_timer.setInterval(500)
        self.refresh_timer.timeout.connect(self.refresh)

        self.window.chat_panel.send_message.connect(self.send_chat_message)
        self.window.chat_panel.toggle_mute.connect(self.toggle_voice)
        self.window.shortcut_lock.activated.connect(self.toggle_lock)
        self.window.shortcut_voice.activated.connect(self.toggle_voice)
        self.window.shortcut_chat.activated.connect(self.window.toggle_chat)
        self.window.shortcut_item.activated.connect(self.scan_copied_item)
        self.window.shortcut_escape.activated.connect(self.close_interactive_panel)

        self.bridge.notification.connect(self.window.notification_widget.show_notification)
        self.bridge.chat_message.connect(self.window.chat_panel.add_message)
        self.bridge.error.connect(lambda text: self.window.notification_widget.show_notification("Error", text))

        self.event_bus.subscribe("overlay_notification", self._on_event)
        self.event_bus.subscribe("conversation_message", self._on_event)
        self.event_bus.subscribe("item_detected", self._on_event)
        self.event_bus.subscribe("currency_context_changed", self._on_event)
        self.event_bus.subscribe("error", self._on_event)

    def start(self) -> int:
        self.window.show()
        self.refresh_timer.start()
        if self.assistant is not None:
            self.sensor_thread = SensorThread(self.assistant, interval=self.assistant.interval)
            self.sensor_thread.start()
        return self.app.exec()

    def stop(self) -> None:
        if self.sensor_thread is not None:
            self.sensor_thread.stop()
            self.sensor_thread.join(timeout=2.0)
        self.refresh_timer.stop()

    def refresh(self) -> None:
        self.window.update_from_state(self.game_state.snapshot())

    def toggle_lock(self) -> None:
        self.window.set_locked(not self.window.locked)
        state = "bloqueado" if self.window.locked else "interactivo"
        self.event_bus.publish("overlay_notification", {"title": "Overlay", "message": state})

    def toggle_voice(self) -> None:
        current = self.game_state.snapshot().get("voice_status")
        new_status = "disabled" if current != "disabled" else "idle"
        self.game_state.set_voice_status(new_status)
        self.event_bus.publish("voice_status_changed", {"status": new_status})
        self.event_bus.publish("overlay_notification", {"title": "Voz", "message": new_status})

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
