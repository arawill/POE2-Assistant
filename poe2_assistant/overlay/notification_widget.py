"""Temporary overlay notifications."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel


class NotificationWidget(QLabel):
    def __init__(self) -> None:
        super().__init__("")
        self.setObjectName("notification")
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_notification(self, title: str, message: str, timeout_ms: int = 3500) -> None:
        self.setText(f"{title}\n{message}")
        self.show()
        self._timer.start(timeout_ms)
