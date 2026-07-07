"""Pretty terminal output for clipboard item reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def format_clipboard_item_report(
    report: dict[str, object],
    output_path: str | Path | None = None,
    raw_output_path: str | Path | None = None,
    include_raw: bool = False,
) -> str:
    item = report.get("item", {})
    raw = report.get("raw", {})
    if not isinstance(item, dict):
        item = {}
    if not isinstance(raw, dict):
        raw = {}

    lines: list[str] = []
    lines.append("=" * 64)
    lines.append("ITEM COPIADO")
    lines.append("=" * 64)
    lines.append("")
    lines.append(_headline(item))
    if item.get("name"):
        lines.append(str(item["name"]))
    if item.get("base_type"):
        lines.append(str(item["base_type"]))
    lines.append("")

    lines.extend(_basic_lines(item))
    lines.extend(_defence_lines(item))
    lines.extend(_requirement_lines(item))
    lines.extend(_socket_lines(item))
    lines.extend(_rune_lines(item))
    lines.extend(_explicit_modifier_lines(item))
    lines.extend(_unmatched_lines(item))

    lines.append("")
    lines.append("Archivos:")
    if raw_output_path:
        lines.append(f"- Raw copy: {raw_output_path}")
    if output_path:
        lines.append(f"- JSON: {output_path}")

    if include_raw:
        lines.append("")
        lines.append("Raw clipboard:")
        lines.append(str(raw.get("clipboard_text") or ""))

    return "\n".join(lines)


def print_clipboard_item_report(
    report: dict[str, object],
    output_path: str | Path | None = None,
    raw_output_path: str | Path | None = None,
    include_raw: bool = False,
) -> None:
    print(
        format_clipboard_item_report(
            report,
            output_path=output_path,
            raw_output_path=raw_output_path,
            include_raw=include_raw,
        )
    )


def write_clipboard_item_summary(
    report: dict[str, object],
    summary_path: str | Path,
    output_path: str | Path | None = None,
    raw_output_path: str | Path | None = None,
) -> None:
    path = Path(summary_path)
    if path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        format_clipboard_item_report(
            report,
            output_path=output_path,
            raw_output_path=raw_output_path,
        ),
        encoding="utf-8",
    )


def _headline(item: dict[str, Any]) -> str:
    rarity = str(item.get("rarity") or "unknown").title()
    item_class = item.get("item_class_raw") or item.get("item_class") or "Item"
    return f"{rarity} {item_class}"


def _basic_lines(item: dict[str, Any]) -> list[str]:
    lines = []
    if item.get("item_level") is not None:
        lines.append(f"Item Level: {item['item_level']}")
    quality = item.get("quality")
    if isinstance(quality, dict) and quality.get("value") is not None:
        suffix = " augmented" if quality.get("augmented") else ""
        lines.append(f"Quality: {quality['value']}%{suffix}")
    lines.append(f"Corrupted: {'Yes' if item.get('corrupted') else 'No'}")
    if item.get("mirrored"):
        lines.append("Mirrored: Yes")
    lines.append("")
    return lines


def _defence_lines(item: dict[str, Any]) -> list[str]:
    defences = item.get("defences")
    if not isinstance(defences, dict):
        return []

    entries = []
    labels = {
        "armour": "Armour",
        "evasion": "Evasion",
        "energy_shield": "Energy Shield",
        "block": "Block",
    }
    for key, label in labels.items():
        value = defences.get(key)
        if value is None:
            continue
        entries.append(f"- {label}: {_property_text(value)}")

    if not entries:
        return []
    return ["Defences:", *entries, ""]


def _requirement_lines(item: dict[str, Any]) -> list[str]:
    requirements = item.get("requirements")
    if not isinstance(requirements, dict):
        return []

    entries = []
    labels = {"level": "Level", "str": "Str", "dex": "Dex", "int": "Int"}
    for key, label in labels.items():
        value = requirements.get(key)
        if value is not None:
            entries.append(f"- {label}: {value}")

    if not entries:
        return []
    return ["Requirements:", *entries, ""]


def _socket_lines(item: dict[str, Any]) -> list[str]:
    sockets = item.get("sockets")
    if not isinstance(sockets, list) or not sockets:
        return []
    return ["Sockets:", f"- {' '.join(str(socket) for socket in sockets)}", ""]


def _rune_lines(item: dict[str, Any]) -> list[str]:
    rune_modifiers = item.get("rune_modifiers")
    if not isinstance(rune_modifiers, list) or not rune_modifiers:
        return []
    lines = ["Rune modifiers:"]
    for modifier in rune_modifiers:
        if isinstance(modifier, dict):
            lines.append(f"- {modifier.get('text') or modifier.get('raw_text')}")
    lines.append("")
    return lines


def _explicit_modifier_lines(item: dict[str, Any]) -> list[str]:
    modifiers = item.get("explicit_modifiers")
    if not isinstance(modifiers, list) or not modifiers:
        return []

    lines = ["Explicit modifiers:"]
    for modifier in modifiers:
        if not isinstance(modifier, dict):
            continue
        header = _modifier_header(modifier)
        lines.append(header)
        stats = modifier.get("stats")
        if isinstance(stats, list) and stats:
            for stat in stats:
                if isinstance(stat, dict):
                    lines.append(f"  - {_stat_line(stat)}")
        else:
            for raw_line in modifier.get("lines", []):
                lines.append(f"  - {raw_line}")
        lines.append("")
    return lines


def _unmatched_lines(item: dict[str, Any]) -> list[str]:
    unmatched = item.get("unmatched_modifiers")
    if not isinstance(unmatched, list) or not unmatched:
        return []
    lines = ["Unmatched:"]
    for modifier in unmatched:
        if isinstance(modifier, dict):
            lines.append(f"- {modifier.get('raw_text')} ({modifier.get('reason')})")
        else:
            lines.append(f"- {modifier}")
    lines.append("")
    return lines


def _modifier_header(modifier: dict[str, Any]) -> str:
    affix_type = str(modifier.get("affix_type") or "?").upper()
    tier = modifier.get("tier")
    tier_text = f"T{tier}" if tier is not None else "T?"
    name = modifier.get("modifier_name") or "Unknown"
    source_prefix = "[DESECRATED] " if modifier.get("source") == "desecrated" else ""
    tags = modifier.get("tags")
    tag_text = ""
    if isinstance(tags, list) and tags:
        tag_text = " - " + ", ".join(str(tag) for tag in tags)
    return f"{source_prefix}[{affix_type}] {tier_text} {name}{tag_text}"


def _stat_line(stat: dict[str, Any]) -> str:
    text = str(stat.get("text") or stat.get("raw_text") or "")
    values = stat.get("values")
    if isinstance(values, list) and values:
        first = values[0]
        if isinstance(first, dict) and first.get("value") is not None:
            value = first.get("value")
            minimum = first.get("min")
            maximum = first.get("max")
            if minimum is not None and maximum is not None:
                return f"{text} (roll {value} / range {minimum}-{maximum})"
            return f"{text} (roll {value})"
    return text


def _property_text(value: Any) -> str:
    if isinstance(value, dict):
        text = str(value.get("value"))
        if value.get("augmented"):
            text += " augmented"
        return text
    return str(value)


def format_report_json(report: dict[str, object]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False)
