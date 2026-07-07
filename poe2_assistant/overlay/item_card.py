"""Last copied item card."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class ItemCard(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.title = QLabel("Item")
        self.body = QLabel("Sin item copiado")
        self.body.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.body)

    def update_item(self, report: dict[str, Any] | None) -> None:
        if not report:
            self.body.setText("Sin item copiado")
            return
        item = report.get("item", {})
        if not isinstance(item, dict):
            self.body.setText("Item invalido")
            return
        lines = [
            str(item.get("name") or item.get("base_type") or "Item desconocido"),
        ]
        if item.get("base_type") and item.get("name"):
            lines.append(str(item["base_type"]))
        lines.append(f"Rareza: {item.get('rarity') or 'unknown'}")
        if item.get("item_level") is not None:
            lines.append(f"Item level: {item['item_level']}")
        if item.get("has_desecrated_modifier"):
            lines.append("Desecrated: si")
        modifiers = item.get("explicit_modifiers")
        if isinstance(modifiers, list) and modifiers:
            lines.append("Mods:")
            for modifier in modifiers[:8]:
                if not isinstance(modifier, dict):
                    continue
                source = modifier.get("source")
                prefix = "[DESECRATED] " if source == "desecrated" else ""
                tier = modifier.get("tier")
                tier_text = f"T{tier}" if tier is not None else "T?"
                name = modifier.get("modifier_name") or modifier.get("raw_header") or "Modifier"
                lines.append(f"- {prefix}{tier_text} {name}")
        warnings = item.get("parse_warnings")
        if isinstance(warnings, list) and warnings:
            lines.append("Warnings:")
            lines.extend(f"- {warning}" for warning in warnings[:4])
        self.body.setText("\n".join(lines))
