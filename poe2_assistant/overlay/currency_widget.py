"""Passive currency summary widget."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


WATCHED_CURRENCIES = {
    "exalted_orb": "Exalted Orb",
    "chaos_orb": "Chaos Orb",
    "divine_orb": "Divine Orb",
    "mirror_of_kalandra": "Mirror of Kalandra",
}


class CurrencyWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.title = QLabel("Currencies")
        self.rows = {name: QLabel(f"{label}: —") for name, label in WATCHED_CURRENCIES.items()}
        layout.addWidget(self.title)
        for row in self.rows.values():
            layout.addWidget(row)

    def update_currencies(self, currencies: dict[str, object]) -> None:
        for name, label in WATCHED_CURRENCIES.items():
            value = currencies.get(name)
            text = "—" if value is None else str(value)
            self.rows[name].setText(f"{label}: {text}")
