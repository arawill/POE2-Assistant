"""Parse item tooltip OCR lines into a structured item draft."""

from __future__ import annotations

import re

from .item_normalizer import canonicalize_name, normalize_ocr_text


RARITY_MAP = {
    "normal": "normal",
    "magic": "magic",
    "rare": "rare",
    "unique": "unique",
    "currency": "currency",
}


def _empty_requirements() -> dict[str, int | None]:
    return {"level": None, "str": None, "dex": None, "int": None}


def _empty_defences() -> dict[str, int | float | None]:
    return {"armour": None, "evasion": None, "energy_shield": None, "block": None}


def parse_item_tooltip(lines: list[str]) -> dict[str, object]:
    clean_lines = [normalize_ocr_text(line) for line in lines]
    clean_lines = [line for line in clean_lines if line and not set(line) <= {"-", "—", "_"}]

    item: dict[str, object] = {
        "name": None,
        "base_type": None,
        "canonical_base_type": None,
        "rarity": None,
        "item_class": None,
        "identified": True,
        "corrupted": False,
        "item_level": None,
        "quality": None,
        "requirements": _empty_requirements(),
        "defences": _empty_defences(),
        "sockets": [],
        "rune_sockets": [],
        "implicit_modifiers": [],
        "explicit_modifiers": [],
        "unmatched_modifiers": [],
    }

    name_index = 0
    for index, line in enumerate(clean_lines):
        rarity_match = re.match(r"Rarity:\s*(\w+)", line, flags=re.IGNORECASE)
        if rarity_match:
            item["rarity"] = RARITY_MAP.get(rarity_match.group(1).lower(), rarity_match.group(1).lower())
            name_index = index + 1
            break

    if item["rarity"] is None and clean_lines:
        first = clean_lines[0].lower()
        if first in RARITY_MAP:
            item["rarity"] = RARITY_MAP[first]
            name_index = 1

    header_lines = _header_candidates(clean_lines[name_index:])
    if item["rarity"] == "rare" and len(header_lines) >= 2:
        item["name"] = header_lines[0]
        item["base_type"] = header_lines[1]
    elif header_lines:
        item["base_type"] = header_lines[0]
        item["name"] = header_lines[0] if item["rarity"] == "unique" else None

    item["canonical_base_type"] = canonicalize_name(item["base_type"])

    modifier_lines: list[str] = []
    for line in clean_lines:
        lower = line.lower()
        if lower == "unidentified":
            item["identified"] = False
            continue
        if lower == "corrupted":
            item["corrupted"] = True
            continue

        if _parse_quality(line, item):
            continue
        if _parse_item_level(line, item):
            continue
        if _parse_defence(line, item):
            continue
        if _parse_requirement(line, item):
            continue
        if _is_header_or_label(line, item):
            continue
        if _looks_like_modifier(line):
            modifier_lines.append(line)

    item["_modifier_lines"] = modifier_lines
    return item


def _header_candidates(lines: list[str]) -> list[str]:
    candidates: list[str] = []
    for line in lines:
        if not line:
            continue
        if ":" in line:
            break
        if _looks_like_modifier(line):
            break
        if line.lower() in {"corrupted", "unidentified"}:
            break
        candidates.append(line)
        if len(candidates) >= 2:
            break
    return candidates


def _parse_quality(line: str, item: dict[str, object]) -> bool:
    match = re.search(r"Quality:\s*\+?(\d+)%", line, flags=re.IGNORECASE)
    if not match:
        return False
    item["quality"] = int(match.group(1))
    return True


def _parse_item_level(line: str, item: dict[str, object]) -> bool:
    match = re.search(r"Item Level:\s*(\d+)", line, flags=re.IGNORECASE)
    if not match:
        return False
    item["item_level"] = int(match.group(1))
    return True


def _parse_defence(line: str, item: dict[str, object]) -> bool:
    mappings = {
        "Armour": "armour",
        "Evasion Rating": "evasion",
        "Energy Shield": "energy_shield",
        "Block": "block",
    }
    for label, key in mappings.items():
        match = re.search(rf"{label}:\s*(\d+)", line, flags=re.IGNORECASE)
        if match:
            item["defences"][key] = int(match.group(1))  # type: ignore[index]
            return True
    return False


def _parse_requirement(line: str, item: dict[str, object]) -> bool:
    if not re.search(r"\bRequires\b|\bLevel\b|\bStr\b|\bDex\b|\bInt\b", line, flags=re.IGNORECASE):
        return False

    requirements = item["requirements"]  # type: ignore[assignment]
    found = False
    patterns = {
        "level": r"(?:Level|Requires Level)\s*(\d+)",
        "str": r"(\d+)\s*Str",
        "dex": r"(\d+)\s*Dex",
        "int": r"(\d+)\s*Int",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, line, flags=re.IGNORECASE)
        if match:
            requirements[key] = int(match.group(1))
            found = True
    return found


def _is_header_or_label(line: str, item: dict[str, object]) -> bool:
    lower = line.lower()
    if lower.startswith("rarity:"):
        return True
    if line == item.get("name") or line == item.get("base_type"):
        return True
    labels = {"requirements:", "sockets:", "rune sockets:"}
    return lower in labels


def _looks_like_modifier(line: str) -> bool:
    lower = line.lower()
    if re.search(r"[+-]\d", line):
        return True
    keywords = [
        "increased",
        "reduced",
        "adds",
        "to maximum",
        "resistance",
        "rarity of items",
        "attack speed",
        "cast speed",
        "movement speed",
    ]
    return any(keyword in lower for keyword in keywords)
