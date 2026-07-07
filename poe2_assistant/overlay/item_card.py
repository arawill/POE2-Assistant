"""Passive item card for the last clipboard report."""

from __future__ import annotations

import copy
import json
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from poe2_assistant.item_summary import format_item_summary


class ItemCard(QWidget):
    """Render an item report without parsing or modifying it."""

    ask_clanker_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._report: dict[str, Any] | None = None

        root = QVBoxLayout(self)
        self.title = QLabel("Item")
        self.title.setObjectName("itemCardTitle")

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(6, 6, 6, 6)
        self.content_layout.setSpacing(8)
        self.scroll.setWidget(self.content)

        button_row = QHBoxLayout()
        self.copy_summary_button = QPushButton("COPIAR RESUMEN")
        self.copy_json_button = QPushButton("COPIAR JSON")
        self.ask_button = QPushButton("PREGUNTAR A CLANKER")
        button_row.addWidget(self.copy_summary_button)
        button_row.addWidget(self.copy_json_button)
        button_row.addWidget(self.ask_button)

        root.addWidget(self.title)
        root.addWidget(self.scroll)
        root.addLayout(button_row)

        self.copy_summary_button.clicked.connect(self.copy_summary)
        self.copy_json_button.clicked.connect(self.copy_json)
        self.ask_button.clicked.connect(self.ask_clanker)
        self.update_item(None)

    def update_item(self, report: dict[str, Any] | None) -> None:
        self._report = copy.deepcopy(report) if isinstance(report, dict) else None
        self._render()

    def copy_summary(self) -> None:
        if not self._report:
            return
        QApplication.clipboard().setText(format_item_summary(self._report))

    def copy_json(self) -> None:
        if not self._report:
            return
        QApplication.clipboard().setText(json.dumps(self._report, indent=2, ensure_ascii=False))

    def ask_clanker(self) -> None:
        if not self._report:
            return
        item = _item_payload(self._report)
        name = item.get("name") or item.get("base_type") or "este item"
        base = item.get("base_type")
        if base and base != name:
            prompt = f"Analiza este item: {name} / {base}. Que mods importantes ves?"
        else:
            prompt = f"Analiza este item: {name}. Que mods importantes ves?"
        self.ask_clanker_requested.emit(prompt)

    def _render(self) -> None:
        _clear_layout(self.content_layout)
        has_report = bool(self._report)
        self.copy_summary_button.setEnabled(has_report)
        self.copy_json_button.setEnabled(has_report)
        self.ask_button.setEnabled(has_report)

        if not self._report:
            self.content_layout.addWidget(QLabel("Sin item copiado"))
            self.content_layout.addStretch(1)
            return

        item = _item_payload(self._report)
        if not item:
            self.content_layout.addWidget(QLabel("Item invalido"))
            self.content_layout.addStretch(1)
            return

        for title, lines in _sections(item):
            if not lines:
                continue
            self.content_layout.addWidget(_section_widget(title, lines))
        self.content_layout.addStretch(1)


def _item_payload(report: dict[str, Any]) -> dict[str, Any]:
    item = report.get("item")
    return item if isinstance(item, dict) else {}


def _sections(item: dict[str, Any]) -> list[tuple[str, list[str]]]:
    return [
        ("CABECERA", _header_lines(item)),
        ("PROPIEDADES", _property_lines(item)),
        ("IMPLICITOS", _implicit_lines(item)),
        ("PREFIJOS", _affix_lines(item, "prefix")),
        ("SUFIJOS", _affix_lines(item, "suffix")),
        ("SOCKETS", _socket_lines(item)),
        ("OTROS", _other_lines(item)),
    ]


def _header_lines(item: dict[str, Any]) -> list[str]:
    name = item.get("name") or item.get("base_type") or "Item desconocido"
    base = item.get("base_type")
    rarity = str(item.get("rarity") or "unknown").upper()
    item_class = _display_item_class(item.get("item_class") or item.get("item_class_raw"))

    lines = [f"{rarity} {item_class}".strip(), str(name)]
    if base and base != name:
        lines.append(str(base))
    return lines


def _property_lines(item: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if item.get("item_level") is not None:
        lines.append(f"Item Level: {item['item_level']}")

    quality = item.get("quality")
    if isinstance(quality, dict) and quality.get("value") is not None:
        suffix = " augmented" if quality.get("augmented") else ""
        lines.append(f"Quality: {quality['value']}%{suffix}")

    requirements = item.get("requirements")
    if isinstance(requirements, dict):
        if requirements.get("level") is not None:
            lines.append(f"Required Level: {requirements['level']}")
        attrs = []
        for key, label in (("str", "Str"), ("dex", "Dex"), ("int", "Int")):
            if requirements.get(key) is not None:
                attrs.append(f"{label} {requirements[key]}")
        if attrs:
            lines.append("Requirements: " + ", ".join(attrs))

    defences = item.get("defences")
    if isinstance(defences, dict):
        for key, label in (
            ("armour", "Armour"),
            ("evasion", "Evasion"),
            ("energy_shield", "Energy Shield"),
            ("block", "Block"),
        ):
            value = defences.get(key)
            line = _value_line(label, value)
            if line:
                lines.append(line)
    return lines


def _implicit_lines(item: dict[str, Any]) -> list[str]:
    implicit = item.get("implicit_modifiers")
    if not isinstance(implicit, list):
        return []
    lines: list[str] = []
    for modifier in implicit:
        if isinstance(modifier, dict):
            text = modifier.get("text") or modifier.get("raw_text")
            if text:
                lines.append(str(text))
    return lines


def _affix_lines(item: dict[str, Any], affix_type: str) -> list[str]:
    modifiers = _merged_modifiers(item)
    lines: list[str] = []
    for modifier in modifiers:
        if modifier.get("affix_type") != affix_type:
            continue
        lines.extend(_modifier_stat_lines(modifier))
    return lines


def _merged_modifiers(item: dict[str, Any]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str, tuple[str, ...]]] = set()
    for collection_name in ("explicit_modifiers", "desecrated_modifiers"):
        collection = item.get(collection_name)
        if not isinstance(collection, list):
            continue
        for modifier in collection:
            if not isinstance(modifier, dict):
                continue
            lines = modifier.get("lines")
            key = (
                str(modifier.get("source") or ""),
                str(modifier.get("raw_header") or ""),
                tuple(str(line) for line in lines) if isinstance(lines, list) else (),
            )
            if key in seen:
                continue
            seen.add(key)
            merged.append(modifier)
    return merged


def _modifier_stat_lines(modifier: dict[str, Any]) -> list[str]:
    if modifier.get("source") == "desecrated" and modifier.get("unrevealed"):
        return ["[DESECRATED] MOD SIN REVELAR"]

    stats = modifier.get("stats")
    stat_texts: list[str] = []
    if isinstance(stats, list):
        for stat in stats:
            if isinstance(stat, dict):
                text = stat.get("text") or stat.get("raw_text")
                if text:
                    stat_texts.append(str(text))

    if not stat_texts:
        raw_lines = modifier.get("lines")
        if isinstance(raw_lines, list):
            stat_texts = [str(line) for line in raw_lines if line]

    if not stat_texts:
        fallback = modifier.get("raw_header") or modifier.get("modifier_name")
        stat_texts = [str(fallback)] if fallback else []

    if not stat_texts:
        return []

    marker = "[DESECRATED] " if modifier.get("source") == "desecrated" else ""
    tier_suffix = _tier_suffix(modifier)
    result = []
    for index, text in enumerate(stat_texts):
        suffix = tier_suffix if index == len(stat_texts) - 1 else ""
        result.append(f"{marker}{text}{suffix}")
    return result


def _socket_lines(item: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    sockets = item.get("sockets")
    if isinstance(sockets, list) and sockets:
        lines.append("Sockets: " + " ".join(str(socket) for socket in sockets))

    runes = item.get("rune_modifiers")
    if isinstance(runes, list):
        for rune in runes:
            if isinstance(rune, dict):
                text = rune.get("text") or rune.get("raw_text")
                if text:
                    lines.append(f"Rune: {text}")
    return lines


def _other_lines(item: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if item.get("corrupted"):
        lines.append("Corrupted")
    if item.get("mirrored"):
        lines.append("Mirrored")
    if item.get("identified") is False:
        lines.append("Unidentified")

    for modifier in item.get("unmatched_modifiers") or []:
        if isinstance(modifier, dict):
            text = modifier.get("text") or modifier.get("raw_text")
            if text:
                lines.append(f"Sin base local: {text}")

    for warning in item.get("parse_warnings") or []:
        lines.append(f"Warning: {warning}")
    return lines


def _value_line(label: str, value: Any) -> str | None:
    if isinstance(value, dict):
        amount = value.get("value")
        if amount is None:
            return None
        suffix = " augmented" if value.get("augmented") else ""
        return f"{label}: {amount}{suffix}"
    if value is not None:
        return f"{label}: {value}"
    return None


def _tier_suffix(modifier: dict[str, Any]) -> str:
    tier = modifier.get("tier")
    if tier is None:
        return ""
    return f" (T{tier})"


def _display_item_class(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "ITEM"
    return text.replace("_", " ").upper()


def _section_widget(title: str, lines: list[str]) -> QFrame:
    frame = QFrame()
    frame.setObjectName("itemSection")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(8, 6, 8, 6)
    layout.setSpacing(3)
    heading = QLabel(title)
    heading.setObjectName("itemSectionTitle")
    layout.addWidget(heading)
    for line in lines:
        label = QLabel(str(line))
        label.setWordWrap(True)
        layout.addWidget(label)
    return frame


def _clear_layout(layout: QVBoxLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
