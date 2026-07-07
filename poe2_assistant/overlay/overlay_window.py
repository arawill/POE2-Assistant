"""Transparent Clanker overlay window."""

from __future__ import annotations

import logging

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QCursor, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QPushButton, QWidget

from .capture_exclusion import set_excluded_from_capture
from .chat_panel import ChatPanel
from .currency_widget import CurrencyWidget
from .geometry import clamp_rect_to_screens
from .item_card import ItemCard
from .notification_widget import NotificationWidget
from .status_widget import StatusWidget


LOGGER = logging.getLogger(__name__)


class DragBar(QFrame):
    """Small title bar used to move the overlay while it is unlocked."""

    drag_started = Signal()
    drag_finished = Signal()

    def __init__(self, window: "OverlayWindow") -> None:
        super().__init__(window)
        self.window = window
        self._drag_offset: QPoint | None = None
        self.setObjectName("dragBar")
        self.setCursor(QCursor(Qt.SizeAllCursor))
        layout = QGridLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        self.label = QLabel("CLANKER - arrastrar para mover")
        self.state = QLabel("")
        self.state.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.capture_button = QPushButton("")
        self.capture_button.setObjectName("dragBarButton")
        self.close_button = QPushButton("CLOSE CLANKER")
        self.close_button.setObjectName("dragBarButton")
        layout.addWidget(self.label, 0, 0)
        layout.addWidget(self.state, 0, 1)
        layout.addWidget(self.capture_button, 0, 2)
        layout.addWidget(self.close_button, 0, 3)
        self.capture_button.clicked.connect(lambda _checked=False: window.capture_mode_toggle_requested.emit())
        self.close_button.clicked.connect(lambda _checked=False: window.close_requested.emit())

    def set_locked(self, locked: bool) -> None:
        self.setCursor(QCursor(Qt.ArrowCursor if locked else Qt.SizeAllCursor))

    def set_state_text(self, text: str) -> None:
        self.state.setText(text)

    def set_capture_mode(self, private_mode: bool) -> None:
        if private_mode:
            self.capture_button.setText("Capturas: Modo privado")
        else:
            self.capture_button.setText("Capturas: Modo retransmision")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.window.locked or event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        self._drag_offset = event.globalPosition().toPoint() - self.window.frameGeometry().topLeft()
        self.drag_started.emit()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is None or self.window.locked:
            super().mouseMoveEvent(event)
            return
        target = event.globalPosition().toPoint() - self._drag_offset
        self.window.move_clamped(target)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self.drag_finished.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class OverlayWindow(QWidget):
    overlay_state_changed = Signal()
    transition_started = Signal(str)
    transition_finished = Signal(str)
    capture_mode_toggle_requested = Signal()
    close_requested = Signal()

    def __init__(
        self,
        locked: bool = True,
        opacity: float = 0.9,
        scale: float = 1.0,
        exclude_from_capture: bool = True,
    ) -> None:
        super().__init__()
        self.locked = locked
        self.overlay_visible = True
        self.scale = scale
        self.capture_exclusion_requested = exclude_from_capture
        self.capture_exclusion_active = False
        self.setWindowTitle("Clanker")
        self.setWindowOpacity(opacity)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowFlags(self._window_flags())

        self.frame = QFrame()
        self.frame.setObjectName("overlayFrame")
        layout = QGridLayout(self.frame)
        layout.setContentsMargins(10, 10, 10, 10)
        self.drag_bar = DragBar(self)
        self.status_widget = StatusWidget()
        self.currency_widget = CurrencyWidget()
        self.item_card = ItemCard()
        self.chat_panel = ChatPanel()
        self.notification_widget = NotificationWidget()
        layout.addWidget(self.drag_bar, 0, 0, 1, 2)
        layout.addWidget(self.status_widget, 1, 0)
        layout.addWidget(self.currency_widget, 2, 0)
        layout.addWidget(self.item_card, 1, 1, 2, 1)
        layout.addWidget(self.chat_panel, 3, 0, 1, 2)
        layout.addWidget(self.notification_widget, 4, 0, 1, 2)

        root = QGridLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.frame, 0, 0)
        self.resize(int(760 * scale), int(620 * scale))
        self._apply_style()
        self._apply_interaction_flags()
        self._update_overlay_labels()

        self.drag_bar.drag_started.connect(lambda: self.transition_started.emit("moving"))
        self.drag_bar.drag_finished.connect(lambda: self.transition_finished.emit("moving"))

        self.shortcut_visibility = QShortcut(QKeySequence("Shift+Space"), self)
        self.shortcut_lock = QShortcut(QKeySequence("F8"), self)
        self.shortcut_chat = QShortcut(QKeySequence("F10"), self)
        self.shortcut_item = QShortcut(QKeySequence("F11"), self)
        self.shortcut_capture_mode = QShortcut(QKeySequence("Ctrl+Shift+F12"), self)
        self.shortcut_escape = QShortcut(QKeySequence("Esc"), self)

    @property
    def interactive(self) -> bool:
        return self.overlay_visible and not self.locked

    def set_locked(self, locked: bool) -> None:
        if self.locked == locked:
            return
        self.transition_started.emit("flags")
        self.locked = locked
        geometry = self.geometry()
        self._apply_interaction_flags()
        self.setGeometry(geometry)
        if self.overlay_visible:
            self.show()
            self.raise_()
            self.apply_capture_exclusion()
        self._update_overlay_labels()
        self.overlay_state_changed.emit()
        self.transition_finished.emit("flags")

    def show_overlay(self) -> None:
        if self.overlay_visible and self.isVisible():
            return
        self.transition_started.emit("showing")
        self.overlay_visible = True
        self._apply_interaction_flags()
        self.show()
        self.raise_()
        self.apply_capture_exclusion()
        self._update_overlay_labels()
        self.overlay_state_changed.emit()
        LOGGER.info("overlay_shown")
        self.transition_finished.emit("showing")

    def hide_overlay(self) -> None:
        if not self.overlay_visible and not self.isVisible():
            return
        self.transition_started.emit("hiding")
        self.overlay_visible = False
        self.clear_capture_exclusion()
        self.capture_exclusion_active = False
        self.hide()
        self._update_overlay_labels()
        self.overlay_state_changed.emit()
        LOGGER.info("overlay_hidden")
        self.transition_finished.emit("hiding")

    def toggle_overlay_visibility(self) -> bool:
        LOGGER.info("overlay_visibility_hotkey")
        if self.overlay_visible and self.isVisible():
            self.hide_overlay()
        else:
            self.show_overlay()
        return self.overlay_visible

    def set_capture_exclusion_requested(self, enabled: bool) -> None:
        self.capture_exclusion_requested = bool(enabled)
        self.apply_capture_exclusion()
        self._update_overlay_labels()

    def clear_capture_exclusion(self) -> bool:
        if not self.isVisible():
            self.capture_exclusion_active = False
            return False
        cleared = set_excluded_from_capture(self, False)
        self.capture_exclusion_active = False
        return cleared

    def apply_capture_exclusion(self) -> bool:
        if not self.overlay_visible or not self.isVisible():
            self.capture_exclusion_active = False
            return False
        if not self.capture_exclusion_requested:
            self.clear_capture_exclusion()
            self.capture_exclusion_active = False
            return False
        self.capture_exclusion_active = set_excluded_from_capture(self, True)
        if self.capture_exclusion_active:
            LOGGER.info("capture_exclusion_reapplied")
        return self.capture_exclusion_active

    def move_clamped(self, point: QPoint) -> None:
        rect = QRect(point, self.size())
        self.move(clamp_rect_to_screens(rect).topLeft())
        self.overlay_state_changed.emit()

    def toggle_chat(self) -> None:
        self.chat_panel.setVisible(not self.chat_panel.isVisible())

    def update_from_state(self, snapshot: dict[str, object]) -> None:
        self.status_widget.update_from_state(snapshot)
        currencies = snapshot.get("currencies", {})
        self.currency_widget.update_currencies(currencies if isinstance(currencies, dict) else {})
        last_item = snapshot.get("last_item")
        self.item_card.update_item(last_item if isinstance(last_item, dict) else None)
        self._update_overlay_labels()

    def _apply_interaction_flags(self) -> None:
        self.setAttribute(Qt.WA_TransparentForMouseEvents, self.overlay_visible and self.locked)
        self.setWindowFlags(self._window_flags())

    def _window_flags(self) -> Qt.WindowType:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        if self.overlay_visible and self.locked and hasattr(Qt, "WindowTransparentForInput"):
            flags |= Qt.WindowTransparentForInput
        return flags

    def _update_overlay_labels(self) -> None:
        if self.locked:
            text = "Overlay bloqueado | F8 para interactuar | Shift+Espacio para ocultar"
            bar = "Bloqueado"
        else:
            text = "Overlay interactivo | Arrastra desde la barra superior | F8 para bloquear"
            bar = "Interactivo"
        capture_text = (
            "Capturas: Modo privado"
            if self.capture_exclusion_requested
            else "Capturas: Modo retransmision"
        )
        self.drag_bar.set_locked(self.locked)
        self.drag_bar.set_state_text(bar)
        self.drag_bar.set_capture_mode(self.capture_exclusion_requested)
        self.status_widget.set_overlay_status(text)
        self.status_widget.set_capture_status(capture_text)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            #overlayFrame {
                background: rgba(10, 14, 18, 210);
                border: 1px solid rgba(110, 190, 255, 170);
                border-radius: 8px;
            }
            #dragBar {
                background: rgba(16, 34, 48, 180);
                border-radius: 5px;
            }
            #dragBarButton {
                background: rgba(25, 70, 95, 190);
                color: #dcecff;
                border: 1px solid rgba(120, 180, 220, 120);
                border-radius: 4px;
                padding: 4px 8px;
            }
            QLabel, QTextEdit, QLineEdit {
                color: #dcecff;
                font-size: 13px;
            }
            #title {
                color: #7ed4ff;
                font-size: 20px;
                font-weight: 700;
            }
            QTextEdit, QLineEdit {
                background: rgba(0, 0, 0, 90);
                border: 1px solid rgba(120, 160, 190, 120);
                border-radius: 4px;
            }
            QPushButton {
                background: rgba(40, 95, 130, 190);
                color: white;
                border: 0;
                border-radius: 4px;
                padding: 6px 10px;
            }
            #notification {
                color: #fff7c0;
                background: rgba(60, 48, 10, 190);
                border-radius: 4px;
                padding: 8px;
            }
            #itemSection {
                background: rgba(0, 0, 0, 70);
                border: 1px solid rgba(120, 160, 190, 70);
                border-radius: 5px;
            }
            #itemSectionTitle, #itemCardTitle {
                color: #7ed4ff;
                font-weight: 700;
            }
            """
        )
