"""Transparent Clanker overlay window."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QGridLayout, QWidget

from .chat_panel import ChatPanel
from .currency_widget import CurrencyWidget
from .item_card import ItemCard
from .notification_widget import NotificationWidget
from .status_widget import StatusWidget


class OverlayWindow(QWidget):
    def __init__(self, locked: bool = True, opacity: float = 0.9, scale: float = 1.0) -> None:
        super().__init__()
        self.locked = locked
        self.scale = scale
        self.setWindowTitle("Clanker")
        self.setWindowOpacity(opacity)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)

        self.frame = QFrame()
        self.frame.setObjectName("overlayFrame")
        layout = QGridLayout(self.frame)
        self.status_widget = StatusWidget()
        self.currency_widget = CurrencyWidget()
        self.item_card = ItemCard()
        self.chat_panel = ChatPanel()
        self.notification_widget = NotificationWidget()
        layout.addWidget(self.status_widget, 0, 0)
        layout.addWidget(self.currency_widget, 1, 0)
        layout.addWidget(self.item_card, 0, 1, 2, 1)
        layout.addWidget(self.chat_panel, 2, 0, 1, 2)
        layout.addWidget(self.notification_widget, 3, 0, 1, 2)

        root = QGridLayout(self)
        root.addWidget(self.frame, 0, 0)
        self.resize(int(760 * scale), int(620 * scale))
        self._apply_style()
        self.set_locked(locked)

        self.shortcut_lock = QShortcut(QKeySequence("F8"), self)
        self.shortcut_voice = QShortcut(QKeySequence("F9"), self)
        self.shortcut_chat = QShortcut(QKeySequence("F10"), self)
        self.shortcut_item = QShortcut(QKeySequence("F11"), self)
        self.shortcut_escape = QShortcut(QKeySequence("Esc"), self)

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        self.setAttribute(Qt.WA_TransparentForMouseEvents, locked)
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        if locked and hasattr(Qt, "WindowTransparentForInput"):
            flags |= Qt.WindowTransparentForInput
        self.setWindowFlags(flags)
        self.show()

    def toggle_chat(self) -> None:
        self.chat_panel.setVisible(not self.chat_panel.isVisible())

    def update_from_state(self, snapshot: dict[str, object]) -> None:
        self.status_widget.update_from_state(snapshot)
        currencies = snapshot.get("currencies", {})
        self.currency_widget.update_currencies(currencies if isinstance(currencies, dict) else {})
        last_item = snapshot.get("last_item")
        self.item_card.update_item(last_item if isinstance(last_item, dict) else None)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            #overlayFrame {
                background: rgba(10, 14, 18, 210);
                border: 1px solid rgba(110, 190, 255, 170);
                border-radius: 8px;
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
            """
        )
