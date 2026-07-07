"""Currency summary widget."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


WATCHED_CURRENCIES = {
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
        self.rows = {name: QLabel(f"{label}: —") for name, label in WATCHED_CURRENCIES.items()}
        self.last_scan = QLabel("Ultima lectura valida: —")
        self.status = QLabel("Estado: sin lectura valida")
        layout.addWidget(self.title)
        for row in self.rows.values():
            layout.addWidget(row)
        layout.addWidget(self.last_scan)
        layout.addWidget(self.status)

    def update_currencies(self, currencies: dict[str, object]) -> None:
        self.update_from_state({}, currencies)

    def update_from_state(self, snapshot: dict[str, object], currencies: dict[str, object]) -> None:
        for name, label in WATCHED_CURRENCIES.items():
            value = currencies.get(name)
            text = "—" if value is None else str(value)
            self.rows[name].setText(f"{label}: {text}")

        last_valid = snapshot.get("last_valid_currency_scan")
        scanned_at = None
        if isinstance(last_valid, dict):
            scanned_at = last_valid.get("scanned_at")
        self.last_scan.setText(f"Ultima lectura valida: {_format_time(scanned_at)}")
        self.status.setText(f"Estado: {snapshot.get('currency_scan_status', 'sin lectura valida')}")


def _format_time(value: object) -> str:
    if not isinstance(value, str) or not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return parsed.astimezone().strftime("%H:%M:%S")
