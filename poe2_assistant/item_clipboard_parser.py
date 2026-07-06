"""Parse the exact item text copied by Path of Exile 2."""

from __future__ import annotations

import re
from typing import Any

from .item_normalizer import canonicalize_mod_text, normalize_spaces
from .mod_database import ModDatabase


SEPARATOR = "--------"
MODIFIER_HEADER_RE = re.compile(
    r'^\{\s*(Prefix|Suffix)\s+Modifier\s+"([^"]+)"\s+\(Tier:\s*(\d+)\)'
    r'(?:\s*(?:\u2014|-|\?)\s*([^}]+?))?\s*\}$',
    re.IGNORECASE,
)
VALUE_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)(?:\(([-+]?\d+(?:\.\d+)?)-([-+]?\d+(?:\.\d+)?)\))?")


def parse_clipboard_item(
    raw_text: str,
    mod_database: ModDatabase | None = None,
    item_class: str | None = None,
) -> dict[str, object]:
    lines = _clean_lines(raw_text)
    sections = split_sections(lines)
    item = _empty_item()

    _parse_header(sections[0] if sections else lines, item)

    explicit_modifiers: list[dict[str, object]] = []
    unmatched_modifiers: list[dict[str, object]] = []
    current_modifier: dict[str, object] | None = None
    seen_explicit_header = False

    for line in lines:
        if line == SEPARATOR:
            continue
        if _parse_common_property(line, item):
            continue

        header = _parse_modifier_header(line)
        if header is not None:
            if current_modifier is not None:
                _finalize_modifier(current_modifier, mod_database, item_class)
                explicit_modifiers.append(current_modifier)
            current_modifier = header
            seen_explicit_header = True
            continue

        if _is_header_line(line, item):
            continue

        if _is_rune_modifier(line):
            item["rune_modifiers"].append(_parse_rune_modifier(line))  # type: ignore[index, union-attr]
            continue

        if current_modifier is not None and _looks_like_stat_line(line):
            current_modifier["lines"].append(line)  # type: ignore[index, union-attr]
            continue

        if _looks_like_stat_line(line):
            stat = parse_stat_line(line)
            _enrich_stat(stat, mod_database, item_class)
            if seen_explicit_header:
                unmatched_modifiers.append(
                    {
                        "raw_text": line,
                        "reason": "modifier_line_without_header",
                    }
                )
            else:
                item["implicit_modifiers"].append(stat)  # type: ignore[index, union-attr]

    if current_modifier is not None:
        _finalize_modifier(current_modifier, mod_database, item_class)
        explicit_modifiers.append(current_modifier)

    item["explicit_modifiers"] = explicit_modifiers
    item["unmatched_modifiers"] = unmatched_modifiers
    return item


def split_sections(lines: list[str]) -> list[list[str]]:
    sections: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line == SEPARATOR:
            sections.append(current)
            current = []
            continue
        current.append(line)
    sections.append(current)
    return sections


def parse_stat_line(raw_text: str) -> dict[str, object]:
    values: list[dict[str, int | float | None]] = []

    def display_replacer(match: re.Match[str]) -> str:
        raw_value = match.group(1)
        value = _number(match.group(1))
        minimum = _number(match.group(2))
        maximum = _number(match.group(3))
        values.append({"value": value, "min": minimum, "max": maximum})
        formatted = _format_number(value)
        if raw_value.startswith("+"):
            return f"+{formatted}"
        return formatted

    def pattern_replacer(match: re.Match[str]) -> str:
        raw_value = match.group(1)
        if raw_value.startswith("+"):
            return "+#"
        if raw_value.startswith("-"):
            return "-#"
        return "#"

    text = VALUE_RE.sub(display_replacer, raw_text)
    normalized_pattern = VALUE_RE.sub(pattern_replacer, raw_text)

    return {
        "raw_text": raw_text,
        "text": normalize_spaces(text),
        "normalized_pattern": normalize_spaces(normalized_pattern),
        "values": values,
        "stat_id": None,
        "trade_stat_id": None,
        "canonical_name": None,
        "confidence": None,
    }


def raw_debug_payload(raw_text: str) -> dict[str, object]:
    lines = _clean_lines(raw_text)
    return {
        "clipboard_text": raw_text,
        "lines": lines,
        "sections": split_sections(lines),
    }


def canonical_item_class_from_raw(item_class_raw: str | None) -> str | None:
    if not item_class_raw:
        return None
    normalized = normalize_spaces(item_class_raw).lower()
    mapping = {
        "boots": "boots",
        "body armours": "body_armour",
        "body armour": "body_armour",
        "gloves": "gloves",
        "helmets": "helmet",
        "helmet": "helmet",
        "rings": "ring",
        "ring": "ring",
        "amulets": "amulet",
        "amulet": "amulet",
        "belts": "belt",
        "belt": "belt",
        "shields": "shield",
        "shield": "shield",
        "foci": "focus",
        "focus": "focus",
        "quivers": "quiver",
        "quiver": "quiver",
    }
    return mapping.get(normalized, normalized.replace(" ", "_"))


def _empty_item() -> dict[str, Any]:
    return {
        "item_class_raw": None,
        "rarity": None,
        "name": None,
        "base_type": None,
        "canonical_base_type": None,
        "item_class": None,
        "identified": True,
        "corrupted": False,
        "mirrored": False,
        "item_level": None,
        "quality": None,
        "requirements": {"level": None, "str": None, "dex": None, "int": None},
        "defences": {"armour": None, "evasion": None, "energy_shield": None, "block": None},
        "sockets": [],
        "rune_modifiers": [],
        "implicit_modifiers": [],
        "explicit_modifiers": [],
        "unmatched_modifiers": [],
    }


def _clean_lines(raw_text: str) -> list[str]:
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    return [normalize_spaces(line) for line in normalized.split("\n") if normalize_spaces(line)]


def _parse_header(header_lines: list[str], item: dict[str, Any]) -> None:
    content_lines: list[str] = []
    for line in header_lines:
        if line.lower().startswith("item class:"):
            item["item_class_raw"] = _after_colon(line)
            continue
        if line.lower().startswith("rarity:"):
            item["rarity"] = _after_colon(line).lower()
            continue
        content_lines.append(line)

    if len(content_lines) >= 2:
        item["name"] = content_lines[0]
        item["base_type"] = content_lines[1]
    elif content_lines:
        item["base_type"] = content_lines[0]


def _parse_common_property(line: str, item: dict[str, Any]) -> bool:
    lower = line.lower()
    if lower == "corrupted":
        item["corrupted"] = True
        return True
    if lower == "mirrored":
        item["mirrored"] = True
        return True
    if lower == "unidentified":
        item["identified"] = False
        return True

    if lower.startswith("quality:"):
        value = _first_int(line)
        item["quality"] = {"value": value, "augmented": "augmented" in lower}
        return True

    defence_key = _defence_key(line)
    if defence_key:
        value = _first_int(line)
        item["defences"][defence_key] = {"value": value, "augmented": "augmented" in lower}
        return True

    if lower.startswith("requires:"):
        _parse_requirements(line, item["requirements"])
        return True

    if lower.startswith("sockets:"):
        item["sockets"] = _parse_sockets(_after_colon(line))
        return True

    if lower.startswith("item level:"):
        item["item_level"] = _first_int(line)
        return True

    return False


def _parse_modifier_header(line: str) -> dict[str, object] | None:
    match = MODIFIER_HEADER_RE.match(line)
    if not match:
        return None
    tags = []
    if match.group(4):
        tags = [normalize_spaces(tag) for tag in match.group(4).split(",") if normalize_spaces(tag)]
    return {
        "affix_type": match.group(1).lower(),
        "modifier_name": match.group(2),
        "tier": int(match.group(3)),
        "tier_source": "clipboard",
        "tags": tags,
        "raw_header": line,
        "lines": [],
        "stats": [],
    }


def _finalize_modifier(
    modifier: dict[str, object],
    mod_database: ModDatabase | None,
    item_class: str | None,
) -> None:
    stats: list[dict[str, object]] = []
    for line in modifier.get("lines", []):
        if not isinstance(line, str):
            continue
        stat = parse_stat_line(line)
        _enrich_stat(stat, mod_database, item_class)
        stats.append(stat)
    modifier["stats"] = stats


def _enrich_stat(
    stat: dict[str, object],
    mod_database: ModDatabase | None,
    item_class: str | None,
) -> None:
    if mod_database is None:
        return
    text = str(stat.get("text") or "")
    match = mod_database.match(canonicalize_mod_text(text), item_class=item_class)
    if match is None:
        return
    mod_stat, _ = match
    stat["stat_id"] = mod_stat.id
    stat["trade_stat_id"] = mod_stat.trade_stat_id
    stat["canonical_name"] = mod_stat.canonical_name
    stat["confidence"] = 0.95


def _parse_rune_modifier(line: str) -> dict[str, object]:
    text = re.sub(r"\s*\(rune\)\s*$", "", line, flags=re.IGNORECASE)
    return {
        "raw_text": line,
        "text": normalize_spaces(text),
        "source": "rune",
    }


def _parse_requirements(line: str, requirements: dict[str, int | None]) -> None:
    match = re.search(r"Level\s+(\d+)", line, flags=re.IGNORECASE)
    if match:
        requirements["level"] = int(match.group(1))

    for key, label in (("str", "Str"), ("dex", "Dex"), ("int", "Int")):
        match = re.search(rf"(\d+)\s+{label}\b", line, flags=re.IGNORECASE)
        if match:
            requirements[key] = int(match.group(1))


def _parse_sockets(raw_sockets: str) -> list[str]:
    cleaned = raw_sockets.replace(",", " ")
    return [socket for socket in cleaned.split() if socket]


def _is_header_line(line: str, item: dict[str, Any]) -> bool:
    lower = line.lower()
    if lower.startswith("item class:") or lower.startswith("rarity:"):
        return True
    return line in {item.get("name"), item.get("base_type")}


def _is_rune_modifier(line: str) -> bool:
    return "(rune)" in line.lower()


def _looks_like_stat_line(line: str) -> bool:
    return bool(VALUE_RE.search(line))


def _defence_key(line: str) -> str | None:
    label = line.split(":", 1)[0].strip().lower()
    mapping = {
        "armour": "armour",
        "evasion rating": "evasion",
        "energy shield": "energy_shield",
        "block": "block",
    }
    return mapping.get(label)


def _after_colon(line: str) -> str:
    return normalize_spaces(line.split(":", 1)[1]) if ":" in line else normalize_spaces(line)


def _first_int(line: str) -> int | None:
    match = re.search(r"[+-]?(\d+)", line)
    return int(match.group(1)) if match else None


def _number(raw: str | None) -> int | float | None:
    if raw is None:
        return None
    value = float(raw)
    return int(value) if value.is_integer() else value


def _format_number(value: int | float | None) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and not value.is_integer():
        return str(value)
    return str(int(value))
