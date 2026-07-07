"""Chat panel widget."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class ChatPanel(QWidget):
    send_message = Signal(str)
    toggle_mute = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.history = QTextEdit()
        self.history.setReadOnly(True)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Habla con Clanker...")
        self.send_button = QPushButton("Enviar")
        self.mute_button = QPushButton("Silenciar")

        row = QHBoxLayout()
        row.addWidget(self.input)
        row.addWidget(self.send_button)
        row.addWidget(self.mute_button)
        layout.addWidget(self.history)
        layout.addLayout(row)

        self.send_button.clicked.connect(self._send)
        self.input.returnPressed.connect(self._send)
        self.mute_button.clicked.connect(self.toggle_mute.emit)

    def add_message(self, role: str, content: str) -> None:
        self.history.append(f"<b>{role}</b>: {content}")

    def set_draft(self, content: str) -> None:
        self.input.setText(content)
        self.input.setFocus()
        self.input.selectAll()

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.send_message.emit(text)
