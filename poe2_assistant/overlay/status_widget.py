"""Status panel for Clanker overlay."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class StatusWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.title = QLabel("CLANKER")
        self.title.setObjectName("title")
        self.status = QLabel("* Activo")
        self.voice = QLabel("Voz: desactivada")
        self.conversation = QLabel("Chat: idle")
        self.overlay = QLabel("Overlay bloqueado")
        layout.addWidget(self.title)
        layout.addWidget(self.status)
        layout.addWidget(self.voice)
        layout.addWidget(self.conversation)
        layout.addWidget(self.overlay)

    def update_from_state(self, snapshot: dict[str, object]) -> None:
        self.status.setText(f"* {snapshot.get('assistant_status', 'idle')}")
        self.voice.setText(f"Voz: {snapshot.get('voice_status', 'disabled')}")
        self.conversation.setText(f"Chat: {snapshot.get('conversation_status', 'idle')}")

    def set_overlay_status(self, text: str) -> None:
        self.overlay.setText(text)
