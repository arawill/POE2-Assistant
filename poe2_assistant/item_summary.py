"""Pretty terminal summaries for scanned item reports."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any


SOURCE_LABELS = {
    "equipped": "equipado",
    "inventory": "inventario",
    "stash": "stash",
    "unknown": "desconocido",
}


def _as_dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _present(value: object) -> bool:
    if value is None or value == "":
        return False
    if isinstance(value, (list, dict)) and not value:
        return False
    return True


def _join_parts(parts: list[str]) -> str:
    return " | ".join(part for part in parts if part)


def _format_defences(defences: dict[str, Any]) -> str | None:
    labels = [
        ("armour", "Armour"),
        ("evasion", "Evasion"),
        ("energy_shield", "ES"),
        ("block", "Block"),
    ]
    parts = [f"{label} {defences[key]}" for key, label in labels if _present(defences.get(key))]
    return ", ".join(parts) if parts else None


def _format_requirements(requirements: dict[str, Any]) -> str | None:
    labels = [
        ("level", "Lvl"),
        ("str", "Str"),
        ("dex", "Dex"),
        ("int", "Int"),
    ]
    parts = [f"{label} {requirements[key]}" for key, label in labels if _present(requirements.get(key))]
    return ", ".join(parts) if parts else None


def _format_confidence(value: object) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    return f"{float(value) * 100:.0f}%"


def _format_modifier(modifier: dict[str, Any]) -> str:
    raw_text = (
        modifier.get("raw_text")
        or modifier.get("normalized_text")
        or modifier.get("text")
        or "(modifier sin texto)"
    )
    tier = modifier.get("tier")
    tier_text = f"T{tier}" if tier is not None else "T?"
    extras: list[str] = []
    if modifier.get("affix_type"):
        extras.append(str(modifier["affix_type"]))
    if modifier.get("canonical_name"):
        extras.append(str(modifier["canonical_name"]))
    confidence = _format_confidence(modifier.get("confidence"))
    if confidence:
        extras.append(confidence)
    suffix = f" [{', '.join(extras)}]" if extras else ""
    return f"{tier_text} {raw_text}{suffix}"


def format_item_summary(
    report: dict[str, object],
    output_path: str | Path | None = None,
    max_mods: int = 8,
) -> str:
    """Return a compact, readable terminal summary for an item report."""

    source = _as_dict(report.get("source"))
    item = _as_dict(report.get("item"))

    item_source = str(source.get("item_source") or "unknown")
    source_label = SOURCE_LABELS.get(item_source, item_source)
    rarity = str(item.get("rarity") or "unknown")
    name = item.get("name")
    base_type = item.get("base_type")

    title = str(name or base_type or "(item sin nombre)")
    subtitle = str(base_type) if name and base_type and name != base_type else None
    corrupted = "corrupted" if item.get("corrupted") else None
    identified = "unidentified" if item.get("identified") is False else None

    meta_parts = [
        rarity,
        f"ilvl {item['item_level']}" if _present(item.get("item_level")) else "",
        f"quality {item['quality']}%" if _present(item.get("quality")) else "",
        corrupted or "",
        identified or "",
    ]

    lines = [
        "",
        "=" * 64,
        f"{time.strftime('[%H:%M:%S]')} ITEM {source_label.upper()}",
        "-" * 64,
        title,
    ]
    if subtitle:
        lines.append(subtitle)

    meta = _join_parts(meta_parts)
    if meta:
        lines.append(meta)

    defences = _format_defences(_as_dict(item.get("defences")))
    if defences:
        lines.append(f"Defensas: {defences}")

    requirements = _format_requirements(_as_dict(item.get("requirements")))
    if requirements:
        lines.append(f"Requisitos: {requirements}")

    explicit_mods = [mod for mod in _as_list(item.get("explicit_modifiers")) if isinstance(mod, dict)]
    unmatched_mods = [mod for mod in _as_list(item.get("unmatched_modifiers")) if isinstance(mod, dict)]

    lines.append("-" * 64)
    if explicit_mods:
        lines.append("Mods identificados:")
        for modifier in explicit_mods[:max_mods]:
            lines.append(f"  - {_format_modifier(modifier)}")
        if len(explicit_mods) > max_mods:
            lines.append(f"  ... {len(explicit_mods) - max_mods} mas")
    else:
        lines.append("Mods identificados: ninguno")

    if unmatched_mods:
        lines.append("Mods sin identificar:")
        for modifier in unmatched_mods[:max_mods]:
            text = modifier.get("raw_text") or modifier.get("normalized_text") or "(sin texto)"
            lines.append(f"  - {text}")
        if len(unmatched_mods) > max_mods:
            lines.append(f"  ... {len(unmatched_mods) - max_mods} mas")

    confidence = _format_confidence(source.get("ocr_confidence"))
    footer_parts = []
    if confidence:
        footer_parts.append(f"OCR {confidence}")
    if output_path:
        footer_parts.append(f"guardado en {output_path}")
    if footer_parts:
        lines.append("-" * 64)
        lines.append(_join_parts(footer_parts))

    lines.append("=" * 64)
    return "\n".join(lines)


def write_item_summary(
    report: dict[str, object],
    summary_path: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    path = Path(summary_path)
    if path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        format_item_summary(report, output_path=output_path),
        encoding="utf-8",
    )
    return path
