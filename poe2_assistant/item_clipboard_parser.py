"""Parse the exact item text copied by Path of Exile 2."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from .item_normalizer import canonicalize_mod_text, normalize_spaces
from .mod_database import ModDatabase


SEPARATOR = "--------"
VALUE_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)(?:\(([-+]?\d+(?:\.\d+)?)-([-+]?\d+(?:\.\d+)?)\))?")
TIER_RE = re.compile(r"\(\s*Tier\s*:\s*(\d+)\s*\)", re.IGNORECASE)
QUOTE_RE = re.compile(r'"([^"]+)"')
DASH_SPLIT_RE = re.compile(r"\s[-\u2013\u2014\u2212?]\s")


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
    seen_structured_modifier = False

    def close_current() -> None:
        nonlocal current_modifier, seen_structured_modifier
        if current_modifier is None:
            return
        _finalize_modifier(current_modifier, mod_database, item_class)
        _store_modifier(item, current_modifier, explicit_modifiers)
        seen_structured_modifier = True
        current_modifier = None

    for line in lines:
        if line == SEPARATOR:
            continue
        if _parse_common_property(line, item):
            continue

        header = parse_modifier_header(line)
        if header is not None:
            close_current()
            current_modifier = header
            if header.get("source") == "desecrated":
                item["has_desecrated_modifier"] = True
                if header.get("unrevealed"):
                    item["unrevealed_desecrated_modifier"] = True
            continue

        if _is_header_line(line, item):
            continue

        if _is_rune_modifier(line):
            item["rune_modifiers"].append(_parse_rune_modifier(line))  # type: ignore[index, union-attr]
            continue

        if current_modifier is not None:
            current_modifier["lines"].append(line)  # type: ignore[index, union-attr]
            continue

        if _looks_like_stat_line(line):
            stat = parse_stat_line(line)
            _enrich_stat(stat, mod_database, item_class)
            if seen_structured_modifier:
                unmatched_modifiers.append(
                    {
                        "raw_text": line,
                        "text": stat.get("text"),
                        "reason": "modifier_line_without_header",
                    }
                )
            else:
                item["implicit_modifiers"].append(stat)  # type: ignore[index, union-attr]
            continue

        if _looks_like_possible_modifier_text(line):
            unmatched_modifiers.append(
                {
                    "raw_text": line,
                    "text": line,
                    "reason": "unclassified_modifier_text",
                }
            )

    close_current()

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


def parse_modifier_header(raw_line: str) -> dict[str, object] | None:
    line = normalize_spaces(raw_line)
    if not line:
        return None

    inner = _strip_wrapping_braces(line)
    normalized = _normalize_header_for_detection(inner)
    lower = normalized.casefold()

    is_unrevealed_desecrated = "unrevealed desecrated modifier" in lower
    is_braced = line.startswith("{") and line.endswith("}")
    has_modifier_word = "modifier" in lower
    has_desecrated_word = "desecrated" in lower

    if not (is_braced or is_unrevealed_desecrated or has_desecrated_word):
        return None
    if not (has_modifier_word or is_braced or has_desecrated_word):
        return None

    affix_type = _detect_affix_type(lower)
    source = _detect_modifier_source(lower, affix_type)
    tier_match = TIER_RE.search(normalized)
    tier = int(tier_match.group(1)) if tier_match else None
    quoted_name = QUOTE_RE.search(inner)
    modifier_name: str | None = quoted_name.group(1) if quoted_name else None
    if is_unrevealed_desecrated and modifier_name is None:
        modifier_name = "Unrevealed Desecrated Modifier"

    return {
        "affix_type": affix_type,
        "source": source,
        "modifier_name": modifier_name,
        "tier": tier,
        "tier_source": "clipboard" if tier is not None else "unknown",
        "tags": _extract_header_tags(normalized, tier_match),
        "raw_header": line,
        "lines": [],
        "stats": [],
        "unrevealed": bool(is_unrevealed_desecrated),
    }


def parse_stat_line(raw_text: str) -> dict[str, object]:
    values: list[dict[str, int | float | None]] = []

    def display_replacer(match: re.Match[str]) -> str:
        raw_value = match.group(1)
        value = _number(raw_value)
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
        "database_match": False,
    }


def raw_debug_payload(raw_text: str) -> dict[str, object]:
    lines = _clean_lines(raw_text)
    return {
        "clipboard_text": raw_text,
        "lines": lines,
        "sections": split_sections(lines),
    }


def debug_parse_clipboard_item(
    raw_text: str,
    mod_database: ModDatabase | None = None,
    item_class: str | None = None,
) -> dict[str, object]:
    lines = _clean_lines(raw_text)
    headers = []
    classifications = []
    item = parse_clipboard_item(raw_text, mod_database=mod_database, item_class=item_class)

    for index, line in enumerate(lines):
        header = parse_modifier_header(line)
        if header is not None:
            headers.append({"line": index, **header})
            classifications.append(
                {
                    "line": index,
                    "text": line,
                    "classification": "modifier_header",
                    "reason": header.get("source"),
                }
            )
            continue
        classifications.append(_classify_debug_line(index, line, item))

    return {
        "clipboard_text": raw_text,
        "lines": lines,
        "sections": split_sections(lines),
        "headers_detected": headers,
        "line_classifications": classifications,
        "result": item,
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
        "desecrated_modifiers": [],
        "has_desecrated_modifier": False,
        "unrevealed_desecrated_modifier": False,
        "unmatched_modifiers": [],
        "parse_warnings": [],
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
        stat["source"] = modifier.get("source")
        _enrich_stat(stat, mod_database, item_class, source=modifier.get("source"))
        stats.append(stat)
    modifier["stats"] = stats


def _store_modifier(
    item: dict[str, Any],
    modifier: dict[str, object],
    explicit_modifiers: list[dict[str, object]],
) -> None:
    source = modifier.get("source")
    affix_type = modifier.get("affix_type")

    if source == "desecrated":
        item["has_desecrated_modifier"] = True
        if modifier.get("unrevealed"):
            item["unrevealed_desecrated_modifier"] = True
        item["desecrated_modifiers"].append(deepcopy(modifier))

    if affix_type in {"prefix", "suffix"}:
        explicit_modifiers.append(modifier)
    elif source == "normal" and _header_mentions_modifier(modifier):
        explicit_modifiers.append(modifier)
    elif source == "desecrated" and _header_mentions_modifier(modifier):
        explicit_modifiers.append(modifier)
    elif affix_type == "implicit" or source == "implicit":
        item["implicit_modifiers"].append(modifier)
    elif modifier.get("lines") or _header_mentions_modifier(modifier):
        explicit_modifiers.append(modifier)


def _enrich_stat(
    stat: dict[str, object],
    mod_database: ModDatabase | None,
    item_class: str | None,
    source: object = None,
) -> None:
    if mod_database is None:
        return
    text = str(stat.get("text") or "")
    stat_source = str(source) if source else None
    match = mod_database.match(canonicalize_mod_text(text), item_class=item_class, source=stat_source)
    if match is None:
        return
    mod_stat, _ = match
    stat["stat_id"] = mod_stat.id
    stat["trade_stat_id"] = mod_stat.trade_stat_id
    stat["canonical_name"] = mod_stat.canonical_name
    stat["confidence"] = 0.95
    stat["database_match"] = True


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
    lower = line.casefold()
    if VALUE_RE.search(line):
        return True
    return any(
        keyword in lower
        for keyword in (
            "increased",
            "reduced",
            "resistance",
            "maximum",
            "cannot be",
            "adds",
        )
    )


def _looks_like_possible_modifier_text(line: str) -> bool:
    lower = line.casefold()
    return "modifier" in lower or "desecrated" in lower or _looks_like_stat_line(line)


def _defence_key(line: str) -> str | None:
    label = line.split(":", 1)[0].strip().lower()
    mapping = {
        "armour": "armour",
        "evasion rating": "evasion",
        "energy shield": "energy_shield",
        "block": "block",
    }
    return mapping.get(label)


def _strip_wrapping_braces(line: str) -> str:
    stripped = line.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped[1:-1].strip()
    return stripped


def _normalize_header_for_detection(line: str) -> str:
    return (
        normalize_spaces(line)
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2212", "-")
    )


def _detect_affix_type(lower_header: str) -> str:
    if "prefix" in lower_header:
        return "prefix"
    if "suffix" in lower_header:
        return "suffix"
    if "implicit" in lower_header:
        return "implicit"
    return "unknown"


def _detect_modifier_source(lower_header: str, affix_type: str) -> str:
    if "desecrated" in lower_header:
        return "desecrated"
    if "rune" in lower_header:
        return "rune"
    if affix_type == "implicit":
        return "implicit"
    if "modifier" in lower_header and affix_type in {"prefix", "suffix"}:
        return "normal"
    return "unknown"


def _extract_header_tags(
    normalized_header: str,
    tier_match: re.Match[str] | None,
) -> list[str]:
    tag_text = ""
    if tier_match is not None:
        tag_text = normalized_header[tier_match.end() :].strip()
    else:
        parts = DASH_SPLIT_RE.split(normalized_header, maxsplit=1)
        if len(parts) == 2:
            tag_text = parts[1].strip()

    tag_text = tag_text.strip("{} -")
    if not tag_text:
        return []
    return [normalize_spaces(tag) for tag in tag_text.split(",") if normalize_spaces(tag)]


def _header_mentions_modifier(modifier: dict[str, object]) -> bool:
    return "modifier" in str(modifier.get("raw_header") or "").casefold()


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


def _classify_debug_line(index: int, line: str, item: dict[str, object]) -> dict[str, object]:
    if line == SEPARATOR:
        return {"line": index, "text": line, "classification": "separator", "reason": None}
    if _parse_common_property(line, deepcopy(item)):  # type: ignore[arg-type]
        return {"line": index, "text": line, "classification": "property", "reason": None}
    if _is_header_line(line, item):  # type: ignore[arg-type]
        return {"line": index, "text": line, "classification": "item_header", "reason": None}
    if _is_rune_modifier(line):
        return {"line": index, "text": line, "classification": "rune_modifier", "reason": None}
    if _looks_like_stat_line(line):
        return {"line": index, "text": line, "classification": "stat_line", "reason": None}
    return {
        "line": index,
        "text": line,
        "classification": "unknown",
        "reason": "no_parser_rule_matched",
    }
