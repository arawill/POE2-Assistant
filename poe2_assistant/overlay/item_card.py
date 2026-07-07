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

        lines: list[str] = []
        lines.extend(_identity_lines(item))
        lines.extend(_quality_and_level_lines(item))
        lines.extend(_defence_lines(item))
        lines.extend(_requirements_lines(item))
        lines.extend(_list_section("Sockets", item.get("sockets")))
        lines.extend(_rune_lines(item))
        lines.extend(_stat_section("Implícitos", item.get("implicit_modifiers")))
        lines.extend(_modifier_section("Prefijos", item.get("explicit_modifiers"), "prefix"))
        lines.extend(_modifier_section("Sufijos", item.get("explicit_modifiers"), "suffix"))
        lines.extend(_modifier_section("Desecrated modifiers", item.get("desecrated_modifiers"), None, desecrated=True))
        lines.extend(_unmatched_lines(item))
        lines.extend(_list_section("Warnings", item.get("parse_warnings")))

        self.body.setText("\n".join(lines[:80]) if lines else "Item sin datos")


def _identity_lines(item: dict[str, Any]) -> list[str]:
    lines = [str(item.get("name") or item.get("base_type") or "Item desconocido")]
    if item.get("base_type") and item.get("name"):
        lines.append(str(item["base_type"]))
    lines.append(f"Rareza: {item.get('rarity') or 'unknown'}")
    return lines


def _quality_and_level_lines(item: dict[str, Any]) -> list[str]:
    lines = []
    if item.get("item_level") is not None:
        lines.append(f"Item level: {item['item_level']}")
    quality = item.get("quality")
    if isinstance(quality, dict) and quality.get("value") is not None:
        suffix = " augmented" if quality.get("augmented") else ""
        lines.append(f"Quality: {quality['value']}%{suffix}")
    return lines


def _defence_lines(item: dict[str, Any]) -> list[str]:
    defences = item.get("defences")
    if not isinstance(defences, dict):
        return []
    lines = ["Defensas:"]
    added = False
    for key, label in (
        ("armour", "Armour"),
        ("evasion", "Evasion"),
        ("energy_shield", "Energy Shield"),
        ("block", "Block"),
    ):
        value = defences.get(key)
        if isinstance(value, dict):
            amount = value.get("value")
            if amount is not None:
                suffix = " augmented" if value.get("augmented") else ""
                lines.append(f"- {label}: {amount}{suffix}")
                added = True
        elif value is not None:
            lines.append(f"- {label}: {value}")
            added = True
    return lines if added else []


def _requirements_lines(item: dict[str, Any]) -> list[str]:
    requirements = item.get("requirements")
    if not isinstance(requirements, dict):
        return []
    lines = ["Requisitos:"]
    added = False
    for key, label in (("level", "Level"), ("str", "Str"), ("dex", "Dex"), ("int", "Int")):
        if requirements.get(key) is not None:
            lines.append(f"- {label}: {requirements[key]}")
            added = True
    return lines if added else []


def _list_section(title: str, values: Any) -> list[str]:
    if not isinstance(values, list) or not values:
        return []
    return [f"{title}:"] + [f"- {value}" for value in values[:8]]


def _rune_lines(item: dict[str, Any]) -> list[str]:
    runes = item.get("rune_modifiers")
    if not isinstance(runes, list) or not runes:
        return []
    lines = ["Runas:"]
    for rune in runes[:6]:
        if isinstance(rune, dict):
            lines.append(f"- {rune.get('text') or rune.get('raw_text')}")
    return lines


def _stat_section(title: str, stats: Any) -> list[str]:
    if not isinstance(stats, list) or not stats:
        return []
    lines = [f"{title}:"]
    for stat in stats[:8]:
        if isinstance(stat, dict):
            lines.append(f"- {stat.get('text') or stat.get('raw_text')}")
    return lines


def _modifier_section(
    title: str,
    modifiers: Any,
    affix_type: str | None,
    *,
    desecrated: bool = False,
) -> list[str]:
    if not isinstance(modifiers, list) or not modifiers:
        return []
    lines = [f"{title}:"]
    added = False
    for modifier in modifiers:
        if not isinstance(modifier, dict):
            continue
        if affix_type is not None and modifier.get("affix_type") != affix_type:
            continue
        if desecrated and modifier.get("source") != "desecrated":
            continue
        lines.extend(_modifier_lines(modifier))
        added = True
    return lines if added else []


def _modifier_lines(modifier: dict[str, Any]) -> list[str]:
    marker = ""
    if modifier.get("source") == "desecrated":
        marker = "[DESECRATED — NO REVELADO] " if modifier.get("unrevealed") else "[DESECRATED] "
    tier = modifier.get("tier")
    tier_text = f"T{tier}" if tier is not None else "T?"
    name = modifier.get("modifier_name") or modifier.get("raw_header") or "Modifier"
    lines = [f"- {marker}{tier_text} {name}"]
    stats = modifier.get("stats")
    if isinstance(stats, list):
        for stat in stats[:4]:
            if isinstance(stat, dict):
                suffix = "" if stat.get("database_match") else " [sin DB]"
                lines.append(f"  · {stat.get('text') or stat.get('raw_text')}{suffix}")
    return lines


def _unmatched_lines(item: dict[str, Any]) -> list[str]:
    unmatched = item.get("unmatched_modifiers")
    if not isinstance(unmatched, list) or not unmatched:
        return []
    lines = ["Mods sin base local:"]
    for modifier in unmatched[:8]:
        if isinstance(modifier, dict):
            lines.append(f"- {modifier.get('text') or modifier.get('raw_text')}")
    return lines
