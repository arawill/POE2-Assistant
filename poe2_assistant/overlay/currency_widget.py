"""Currency summary widget."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


WATCHED = {
    "divine_orb": "Divine Orb",
    "exalted_orb": "Exalted Orb",
    "chaos_orb": "Chaos Orb",
    "mirror_of_kalandra": "Mirror of Kalandra",
}


class CurrencyWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.title = QLabel("Currencies")
        self.rows = {name: QLabel(f"{label}: -") for name, label in WATCHED.items()}
        layout.addWidget(self.title)
        for row in self.rows.values():
            layout.addWidget(row)

    def update_currencies(self, currencies: dict[str, object]) -> None:
        for name, label in WATCHED.items():
            self.rows[name].setText(f"{label}: {currencies.get(name, 0)}")
