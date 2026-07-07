#!/usr/bin/env python
"""Build a local POE2DB snapshot for item bases and modifier tiers.

The importer is intentionally conservative: when a value cannot be parsed
reliably it writes nulls and records a warning instead of inventing data.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


IMPORTER_VERSION = "0.1.0"
POE2DB_BASE_URL = "https://poe2db.tw/us"
USER_AGENT = "Mozilla/5.0 (compatible; POE2-Assistant/0.1; local data importer)"

KNOWN_TAGS = [
    "Elemental Lightning Resistance",
    "Elemental Cold Resistance",
    "Elemental Fire Resistance",
    "Energy Shield",
    "Cold Resistance",
    "Fire Resistance",
    "Lightning Resistance",
    "Elemental",
    "Resistance",
    "Attribute",
    "Physical",
    "Lightning",
    "Critical",
    "Evasion",
    "Armour",
    "Caster",
    "Attack",
    "Minion",
    "Ailment",
    "Damage",
    "Chaos",
    "Charm",
    "Curse",
    "Speed",
    "Cold",
    "Fire",
    "Life",
    "Mana",
    "Aura",
    "Gem",
]


@dataclass(frozen=True)
class BasePage:
    slug: str
    output_file: str
    item_class: str
    trade_category: str | None


@dataclass(frozen=True)
class ModPage:
    slug: str
    output_file: str
    item_classes: list[str]


BASE_PAGES: list[BasePage] = [
    BasePage("Helmets", "helmets.json", "helmet", "armour.helmet"),
    BasePage("Body_Armours", "body_armours.json", "body_armour", "armour.chest"),
    BasePage("Gloves", "gloves.json", "gloves", "armour.gloves"),
    BasePage("Boots", "boots.json", "boots", "armour.boots"),
    BasePage("Rings", "rings.json", "ring", "accessory.ring"),
    BasePage("Amulets", "amulets.json", "amulet", "accessory.amulet"),
    BasePage("Belts", "belts.json", "belt", "accessory.belt"),
    BasePage("Claws", "weapons.json", "claw", "weapon.claw"),
    BasePage("Daggers", "weapons.json", "dagger", "weapon.dagger"),
    BasePage("Wands", "weapons.json", "wand", "weapon.wand"),
    BasePage("One_Hand_Swords", "weapons.json", "one_hand_sword", "weapon.onesword"),
    BasePage("One_Hand_Axes", "weapons.json", "one_hand_axe", "weapon.oneaxe"),
    BasePage("One_Hand_Maces", "weapons.json", "one_hand_mace", "weapon.onemace"),
    BasePage("Sceptres", "weapons.json", "sceptre", "weapon.sceptre"),
    BasePage("Spears", "weapons.json", "spear", "weapon.spear"),
    BasePage("Flails", "weapons.json", "flail", "weapon.flail"),
    BasePage("Bows", "weapons.json", "bow", "weapon.bow"),
    BasePage("Staves", "weapons.json", "staff", "weapon.staff"),
    BasePage("Two_Hand_Swords", "weapons.json", "two_hand_sword", "weapon.twosword"),
    BasePage("Two_Hand_Axes", "weapons.json", "two_hand_axe", "weapon.twoaxe"),
    BasePage("Two_Hand_Maces", "weapons.json", "two_hand_mace", "weapon.twomace"),
    BasePage("Quarterstaves", "weapons.json", "quarterstaff", "weapon.warstaff"),
    BasePage("Crossbows", "weapons.json", "crossbow", "weapon.crossbow"),
    BasePage("Shields", "offhands.json", "shield", "armour.shield"),
    BasePage("Bucklers", "offhands.json", "buckler", "armour.shield"),
    BasePage("Foci", "offhands.json", "focus", "armour.focus"),
    BasePage("Quivers", "offhands.json", "quiver", "weapon.quiver"),
]

MOD_PAGES: list[ModPage] = [
    ModPage("Helmets_str", "helmets_str.json", ["helmet"]),
    ModPage("Helmets_dex", "helmets_dex.json", ["helmet"]),
    ModPage("Helmets_int", "helmets_int.json", ["helmet"]),
    ModPage("Helmets_str_dex", "helmets_str_dex.json", ["helmet"]),
    ModPage("Helmets_str_int", "helmets_str_int.json", ["helmet"]),
    ModPage("Helmets_dex_int", "helmets_dex_int.json", ["helmet"]),
    ModPage("Body_Armours_str", "body_armours_str.json", ["body_armour"]),
    ModPage("Body_Armours_dex", "body_armours_dex.json", ["body_armour"]),
    ModPage("Body_Armours_int", "body_armours_int.json", ["body_armour"]),
    ModPage("Body_Armours_str_dex", "body_armours_str_dex.json", ["body_armour"]),
    ModPage("Body_Armours_str_int", "body_armours_str_int.json", ["body_armour"]),
    ModPage("Body_Armours_dex_int", "body_armours_dex_int.json", ["body_armour"]),
    ModPage("Body_Armours_str_dex_int", "body_armours_str_dex_int.json", ["body_armour"]),
    ModPage("Gloves_str", "gloves_str.json", ["gloves"]),
    ModPage("Gloves_dex", "gloves_dex.json", ["gloves"]),
    ModPage("Gloves_int", "gloves_int.json", ["gloves"]),
    ModPage("Gloves_str_dex", "gloves_str_dex.json", ["gloves"]),
    ModPage("Gloves_str_int", "gloves_str_int.json", ["gloves"]),
    ModPage("Gloves_dex_int", "gloves_dex_int.json", ["gloves"]),
    ModPage("Boots_str", "boots_str.json", ["boots"]),
    ModPage("Boots_dex", "boots_dex.json", ["boots"]),
    ModPage("Boots_int", "boots_int.json", ["boots"]),
    ModPage("Boots_str_dex", "boots_str_dex.json", ["boots"]),
    ModPage("Boots_str_int", "boots_str_int.json", ["boots"]),
    ModPage("Boots_dex_int", "boots_dex_int.json", ["boots"]),
    ModPage("Rings", "rings.json", ["ring"]),
    ModPage("Amulets", "amulets.json", ["amulet"]),
    ModPage("Belts", "belts.json", ["belt"]),
    ModPage("Shields_str", "shields_str.json", ["shield"]),
    ModPage("Shields_str_dex", "shields_str_dex.json", ["shield"]),
    ModPage("Shields_str_int", "shields_str_int.json", ["shield"]),
    ModPage("Bucklers", "bucklers.json", ["buckler"]),
    ModPage("Foci", "foci.json", ["focus"]),
    ModPage("Quivers", "quivers.json", ["quiver"]),
    ModPage("Claws", "claws.json", ["claw"]),
    ModPage("Daggers", "daggers.json", ["dagger"]),
    ModPage("Wands", "wands.json", ["wand"]),
    ModPage("One_Hand_Swords", "one_hand_swords.json", ["one_hand_sword"]),
    ModPage("One_Hand_Axes", "one_hand_axes.json", ["one_hand_axe"]),
    ModPage("One_Hand_Maces", "one_hand_maces.json", ["one_hand_mace"]),
    ModPage("Sceptres", "sceptres.json", ["sceptre"]),
    ModPage("Spears", "spears.json", ["spear"]),
    ModPage("Flails", "flails.json", ["flail"]),
    ModPage("Bows", "bows.json", ["bow"]),
    ModPage("Staves", "staves.json", ["staff"]),
    ModPage("Two_Hand_Swords", "two_hand_swords.json", ["two_hand_sword"]),
    ModPage("Two_Hand_Axes", "two_hand_axes.json", ["two_hand_axe"]),
    ModPage("Two_Hand_Maces", "two_hand_maces.json", ["two_hand_mace"]),
    ModPage("Quarterstaves", "quarterstaves.json", ["quarterstaff"]),
    ModPage("Crossbows", "crossbows.json", ["crossbow"]),
]


class Downloader:
    def __init__(self, cache_dir: Path, refresh: bool, delay: float, timeout: float) -> None:
        self.cache_dir = cache_dir
        self.refresh = refresh
        self.delay = delay
        self.timeout = timeout
        self.last_request_at = 0.0
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch(self, slug: str) -> tuple[str | None, dict[str, object]]:
        url = f"{POE2DB_BASE_URL}/{slug}"
        cache_path = self.cache_dir / f"{slug}.html"
        source = {
            "site": "poe2db",
            "url": url,
            "cache_path": str(cache_path),
            "status": "pending",
        }

        if cache_path.exists() and not self.refresh:
            print(f"[cache] {slug}")
            source["status"] = "cached"
            return cache_path.read_text(encoding="utf-8", errors="replace"), source

        elapsed = time.monotonic() - self.last_request_at
        if self.last_request_at and elapsed < self.delay:
            time.sleep(self.delay - elapsed)

        print(f"[download] {url}")
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except (HTTPError, URLError, TimeoutError) as exc:
            source["status"] = "error"
            source["error"] = str(exc)
            return None, source

        self.last_request_at = time.monotonic()
        text = raw.decode("utf-8", errors="replace")
        cache_path.write_text(text, encoding="utf-8")
        source["status"] = "downloaded"
        return text, source


def clean_text(text: str) -> str:
    text = html.unescape(text)
    text = text.replace("\u00a0", " ")
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def html_to_lines(page_html: str) -> list[str]:
    page_html = re.sub(r"<script\b.*?</script>", " ", page_html, flags=re.IGNORECASE | re.DOTALL)
    page_html = re.sub(r"<style\b.*?</style>", " ", page_html, flags=re.IGNORECASE | re.DOTALL)
    page_html = re.sub(
        r"</(?:p|div|tr|td|th|li|ul|ol|h[1-6]|section|article|br)>",
        "\n",
        page_html,
        flags=re.IGNORECASE,
    )
    page_html = re.sub(r"<br\s*/?>", "\n", page_html, flags=re.IGNORECASE)
    page_html = re.sub(r"<[^>]+>", " ", page_html)
    lines = [clean_text(line) for line in page_html.splitlines()]
    return [line for line in lines if line]


def snippet_to_text(snippet: str) -> str:
    return clean_text(re.sub(r"<[^>]+>", " ", snippet))


def find_last_section(lines: list[str], markers: list[str]) -> int:
    index = -1
    for idx, line in enumerate(lines):
        if any(marker in line for marker in markers):
            index = idx
    return index + 1 if index >= 0 else 0


def is_image_line(line: str) -> bool:
    return line.startswith("Image") or " Image:" in line or "Image:" in line


def is_base_name(line: str) -> bool:
    if not line or len(line) > 80:
        return False
    rejected_bits = [
        " : ",
        "Requires:",
        "Base Movement Speed",
        "Reset",
        "Close",
        "Total",
        "Modifier",
        "Item Level",
        "Crafting",
        "Import Item",
        "Toggle",
        "Community",
        "Powered by",
        "Cookie",
    ]
    if any(bit in line for bit in rejected_bits):
        return False
    if "/" in line and re.search(r"/\d+", line):
        return False
    if re.search(r"[+#%()]", line):
        return False
    return bool(re.search(r"[A-Za-z]", line))


def empty_requirements() -> dict[str, int | float | None]:
    return {"level": None, "str": None, "dex": None, "int": None}


def empty_defences() -> dict[str, int | float | None]:
    return {"armour": None, "evasion": None, "energy_shield": None, "block": None}


def parse_number(value: str) -> int | float:
    parsed = float(value)
    return int(parsed) if parsed.is_integer() else parsed


def parse_requirements(line: str) -> dict[str, int | float | None] | None:
    if not line.startswith("Requires:"):
        return None
    requirements = empty_requirements()
    for key, pattern in {
        "level": r"Level\s+(\d+(?:\.\d+)?)",
        "str": r"(\d+(?:\.\d+)?)\s+Str",
        "dex": r"(\d+(?:\.\d+)?)\s+Dex",
        "int": r"(\d+(?:\.\d+)?)\s+Int",
    }.items():
        match = re.search(pattern, line, flags=re.IGNORECASE)
        if match:
            requirements[key] = parse_number(match.group(1))
    return requirements


def parse_defence(line: str) -> tuple[str, int | float] | None:
    patterns = {
        "armour": r"\bArmou?r\s*:\s*(-?\d+(?:\.\d+)?)",
        "evasion": r"\bEvasion(?: Rating)?\s*:\s*(-?\d+(?:\.\d+)?)",
        "energy_shield": r"\bEnergy Shield\s*:\s*(-?\d+(?:\.\d+)?)",
        "block": r"\bBlock(?: Chance)?\s*:\s*(-?\d+(?:\.\d+)?)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, line, flags=re.IGNORECASE)
        if match:
            return key, parse_number(match.group(1))
    return None


def infer_defence_type(defences: dict[str, int | float | None]) -> str | None:
    active = [key for key in ("armour", "evasion", "energy_shield", "block") if defences.get(key)]
    active = [key for key in active if key != "block"]
    return "_".join(active) if active else None


def parse_base_cards(page_html: str, page: BasePage) -> list[dict[str, object]]:
    url = f"{POE2DB_BASE_URL}/{page.slug}"
    bases: list[dict[str, object]] = []
    chunks = re.split(r'<div class="col"><div class="d-flex border-top rounded">', page_html)

    for chunk in chunks[1:]:
        if "whiteitem" not in chunk:
            continue
        anchors = re.findall(
            r'<a\b[^>]*class="[^"]*\bwhiteitem\b[^"]*"[^>]*>(.*?)</a>',
            chunk,
            flags=re.IGNORECASE | re.DOTALL,
        )
        names = [snippet_to_text(anchor) for anchor in anchors]
        names = [name for name in names if name and is_base_name(name)]
        if not names:
            continue

        base = {
            "name": names[-1],
            "canonical_name": names[-1],
            "item_class": page.item_class,
            "trade_category": page.trade_category,
            "defence_type": None,
            "requirements": empty_requirements(),
            "base_defences": empty_defences(),
            "source": {"site": "poe2db", "url": url},
        }

        for property_html in re.findall(
            r'<div class="property">(.*?)</div>',
            chunk,
            flags=re.IGNORECASE | re.DOTALL,
        ):
            defence = parse_defence(snippet_to_text(property_html))
            if defence is not None:
                key, value = defence
                base["base_defences"][key] = value  # type: ignore[index]

        requirements_match = re.search(
            r'<div class="requirements">(.*?)</div>',
            chunk,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if requirements_match:
            requirements = parse_requirements(snippet_to_text(requirements_match.group(1)))
            if requirements is not None:
                base["requirements"] = requirements

        base["defence_type"] = infer_defence_type(base["base_defences"])  # type: ignore[index]
        bases.append(base)

    return dedupe_by_name(bases)


def parse_bases(page_html: str, page: BasePage, warnings: list[str]) -> list[dict[str, object]]:
    card_bases = parse_base_cards(page_html, page)
    if card_bases:
        return card_bases

    lines = html_to_lines(page_html)
    markers = [f"{page.slug.replace('_', ' ')} Item /", " BaseItem /"]
    start = find_last_section(lines, markers)
    current: dict[str, object] | None = None
    bases: list[dict[str, object]] = []
    expect_name = False
    url = f"{POE2DB_BASE_URL}/{page.slug}"

    def finish_current() -> None:
        nonlocal current
        if current is not None:
            current["defence_type"] = infer_defence_type(current["base_defences"])  # type: ignore[index]
            bases.append(current)
            current = None

    for line in lines[start:]:
        if "Community Wiki" in line or "Similar Games" in line:
            break
        if is_image_line(line):
            finish_current()
            expect_name = True
            continue
        if expect_name and is_base_name(line):
            current = {
                "name": line,
                "canonical_name": line,
                "item_class": page.item_class,
                "trade_category": page.trade_category,
                "defence_type": None,
                "requirements": empty_requirements(),
                "base_defences": empty_defences(),
                "source": {"site": "poe2db", "url": url},
            }
            expect_name = False
            continue
        if current is None:
            continue
        requirements = parse_requirements(line)
        if requirements is not None:
            current["requirements"] = requirements
            continue
        defence = parse_defence(line)
        if defence is not None:
            key, value = defence
            current["base_defences"][key] = value  # type: ignore[index]

    finish_current()
    bases = dedupe_by_name(bases)
    if not bases:
        warnings.append(f"No bases parsed from {url}")
    return bases


def dedupe_by_name(items: list[dict[str, object]]) -> list[dict[str, object]]:
    seen: set[str] = set()
    unique: list[dict[str, object]] = []
    for item in items:
        name = str(item.get("name", "")).casefold()
        if not name or name in seen:
            continue
        seen.add(name)
        unique.append(item)
    return unique


def trim_trailing_tags(text: str) -> str:
    trimmed = text.strip()
    changed = True
    while changed:
        changed = False
        for tag in sorted(KNOWN_TAGS, key=len, reverse=True):
            suffix = f" {tag}"
            if not trimmed.endswith(suffix):
                continue
            candidate = trimmed[: -len(suffix)].rstrip()
            if len(candidate.split()) < 3:
                continue
            if tag == "Resistance" and candidate.split()[-1:] and candidate.split()[-1] in {
                "Fire",
                "Cold",
                "Lightning",
                "Chaos",
                "Elemental",
                "Maximum",
            }:
                continue
            if re.search(r"\b(to|maximum|increased|reduced|more|less|with|per)$", candidate, re.IGNORECASE):
                continue
            trimmed = candidate
            changed = True
            break
    return trimmed


def strip_leading_item_level(line: str) -> tuple[int | None, str]:
    match = re.match(r"^\s*(\d{1,3})\s*(?=[+\-(#])(.+)$", line)
    if not match:
        return None, line.strip()
    return int(match.group(1)), match.group(2).strip()


def strip_trailing_weight(line: str) -> str:
    return re.sub(r"\s+\d+(?:\.\d+)?$", "", line).strip()


def strip_summary_prefix(line: str) -> str:
    return re.sub(r"^(?:\d+\s+){1,4}(?=[A-Za-z+#(-])", "", line).strip()


def trim_to_modifier_start(line: str) -> str:
    if not line:
        return line
    if line[0] in "+-#(":
        return line
    match = re.search(r"[+\-]?#|[+\-]?\(", line)
    return line[match.start() :].strip() if match else line


def extract_range_values(text: str) -> tuple[list[int | float], list[int | float]]:
    min_values: list[int | float] = []
    max_values: list[int | float] = []
    for match in re.finditer(r"\((-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)\)", text):
        min_values.append(parse_number(match.group(1)))
        max_values.append(parse_number(match.group(2)))
    if min_values:
        return min_values, max_values

    signed_values = re.findall(r"(?<![A-Za-z])([+-]?\d+(?:\.\d+)?)(?![A-Za-z])", text)
    if signed_values:
        value = parse_number(signed_values[0])
        return [value], [value]
    return [], []


def pattern_from_mod_text(text: str) -> str:
    text = re.sub(r"\((-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)\)", "#", text)

    def replace_number(match: re.Match[str]) -> str:
        value = match.group(1)
        return f"{value[0]}#" if value.startswith(("+", "-")) else "#"

    text = re.sub(r"(?<![A-Za-z])([+-]?\d+(?:\.\d+)?)(?![A-Za-z])", replace_number, text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"#\s+%", "#%", text)
    return text.strip()


def canonical_id_from_pattern(pattern: str) -> str:
    name = pattern_from_mod_text(pattern)
    name = name.replace("+", " ").replace("-", " ").replace("#", " ")
    name = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").lower()
    return name or "unknown"


def infer_affix_type(pattern: str) -> str | None:
    text = pattern.casefold()
    suffix_keywords = [
        "resistance",
        "attribute",
        "strength",
        "dexterity",
        "intelligence",
        "rarity",
        "accuracy",
        "critical",
        "attack speed",
        "cast speed",
    ]
    prefix_keywords = [
        "maximum life",
        "maximum mana",
        "energy shield",
        "armour",
        "evasion",
        "physical damage",
        "elemental damage",
        "spirit",
    ]
    if any(keyword in text for keyword in suffix_keywords):
        return "suffix"
    if any(keyword in text for keyword in prefix_keywords):
        return "prefix"
    return None


def infer_tags(pattern: str) -> list[str]:
    text = pattern.casefold()
    tags: list[str] = []
    for tag in KNOWN_TAGS:
        if tag.casefold() in text:
            tags.append(tag.lower().replace(" ", "_"))
    return sorted(set(tags))


def is_modifier_candidate(line: str) -> bool:
    if len(line) < 5 or len(line) > 180:
        return False
    if any(bit in line for bit in ["Item Level", "Close", "Reset", "Total", "Requires:"]):
        return False
    return bool(re.search(r"[+#%()]|\d+\s+to\s+\d+", line)) and bool(re.search(r"[A-Za-z]", line))


def parse_mod_line(line: str) -> tuple[int | None, str, list[int | float], list[int | float]] | None:
    cleaned = clean_text(line)
    header_match = re.search(
        r"\bItem Level\b.*?\b(\d{1,3})\s*(?=[+\-(#])(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if header_match:
        item_level = int(header_match.group(1))
        raw = header_match.group(2).strip()
    else:
        item_level, raw = strip_leading_item_level(cleaned)
    raw = strip_summary_prefix(raw)
    raw = trim_to_modifier_start(raw)
    raw = strip_trailing_weight(raw)
    raw = trim_trailing_tags(raw)
    if not raw or raw[0] not in "+-#(":
        return None
    if not is_modifier_candidate(raw):
        return None
    min_values, max_values = extract_range_values(raw)
    if not min_values:
        return None
    pattern = pattern_from_mod_text(raw)
    if not pattern or "#" not in pattern:
        return None
    return item_level, pattern, min_values, max_values


def parse_mods(page_html: str, page: ModPage, warnings: list[str]) -> list[dict[str, object]]:
    lines = html_to_lines(page_html)
    section_end = find_last_section(lines, [" BaseItem /", " Item /"])
    mod_lines = lines[: max(section_end - 1, 0)] if section_end else lines
    url = f"{POE2DB_BASE_URL}/{page.slug}"
    grouped: dict[str, dict[str, object]] = {}

    for line in mod_lines:
        parsed = parse_mod_line(line)
        if parsed is None:
            continue
        item_level, pattern, min_values, max_values = parsed
        key = pattern.casefold()
        entry = grouped.get(key)
        if entry is None:
            stat_name = canonical_id_from_pattern(pattern)
            entry = {
                "source_id": None,
                "name": stat_name.replace("_", " ").title(),
                "text": pattern,
                "normalized_pattern": pattern,
                "item_classes": page.item_classes,
                "tags": infer_tags(pattern),
                "affix_type": infer_affix_type(pattern),
                "source": "normal",
                "is_desecrated": False,
                "generation_type": "explicit",
                "domain": "item",
                "tiers": [],
                "source": {"site": "poe2db", "url": url},
            }
            grouped[key] = entry

        tier = {
            "tier": len(entry["tiers"]) + 1,  # type: ignore[arg-type]
            "item_level": item_level,
            "min_values": min_values or None,
            "max_values": max_values or None,
            "weight": None,
        }
        entry["tiers"].append(tier)  # type: ignore[index]

    mods = sorted(grouped.values(), key=lambda value: str(value.get("normalized_pattern", "")))
    if not mods:
        warnings.append(f"No modifiers parsed from {url}")
    return mods


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False)
        file.write("\n")


def merge_output(existing: dict[str, list[dict[str, object]]], filename: str, rows: list[dict[str, object]]) -> None:
    existing.setdefault(filename, [])
    existing[filename].extend(rows)


def generate_data(output_dir: Path, cache_dir: Path, refresh: bool, delay: float, timeout: float) -> int:
    warnings: list[str] = []
    sources: list[dict[str, object]] = []
    downloader = Downloader(cache_dir=cache_dir, refresh=refresh, delay=delay, timeout=timeout)
    generated_at = datetime.now(timezone.utc).isoformat()

    bases_by_file: dict[str, list[dict[str, object]]] = {}
    mods_by_file: dict[str, list[dict[str, object]]] = {}

    for page in BASE_PAGES:
        html_text, source = downloader.fetch(page.slug)
        source["type"] = "base"
        source["output"] = f"bases/{page.output_file}"
        sources.append(source)
        if html_text is None:
            warnings.append(f"Could not download base page {source['url']}: {source.get('error')}")
            continue
        rows = parse_bases(html_text, page, warnings)
        print(f"  bases {page.slug}: {len(rows)}")
        merge_output(bases_by_file, page.output_file, rows)

    for filename, rows in bases_by_file.items():
        write_json(output_dir / "bases" / filename, dedupe_by_name(rows))

    for page in MOD_PAGES:
        html_text, source = downloader.fetch(page.slug)
        source["type"] = "modifier"
        source["output"] = f"mods/{page.output_file}"
        sources.append(source)
        if html_text is None:
            warnings.append(f"Could not download modifier page {source['url']}: {source.get('error')}")
            continue
        rows = parse_mods(html_text, page, warnings)
        print(f"  mods {page.slug}: {len(rows)}")
        merge_output(mods_by_file, page.output_file, rows)

    for filename, rows in mods_by_file.items():
        write_json(output_dir / "mods" / filename, rows)

    trade_payload = {
        "stats": [],
        "source": {
            "site": "poe2_trade",
            "status": "not_implemented",
            "note": "Fill with real trade stat ids in a later phase.",
        },
    }
    write_json(output_dir / "trade" / "stat_ids.json", trade_payload)

    bases_count = sum(len(dedupe_by_name(rows)) for rows in bases_by_file.values())
    mods_count = sum(len(rows) for rows in mods_by_file.values())
    index_payload = {
        "generated_at": generated_at,
        "importer_version": IMPORTER_VERSION,
        "sources": {
            "primary": "poe2db",
            "base_url": POE2DB_BASE_URL,
        },
        "counts": {
            "bases": bases_count,
            "modifiers": mods_count,
            "source_pages": len(sources),
        },
        "warnings": warnings,
    }
    sources_payload = {
        "generated_at": generated_at,
        "importer_version": IMPORTER_VERSION,
        "sources": sources,
    }
    write_json(output_dir / "index.json", index_payload)
    write_json(output_dir / "sources.json", sources_payload)

    print(f"\nDone. Bases: {bases_count}. Modifiers: {mods_count}. Warnings: {len(warnings)}.")
    if warnings:
        print("Warnings:")
        for warning in warnings[:20]:
            print(f"  - {warning}")
        if len(warnings) > 20:
            print(f"  ... {len(warnings) - 20} more")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Update local POE2DB game data JSON files.")
    parser.add_argument("--output", default="data/game_data", help="Output directory for generated JSON.")
    parser.add_argument("--cache", default="data/cache/poe2db", help="Local HTML cache directory.")
    parser.add_argument("--refresh", action="store_true", help="Download pages even when cache exists.")
    parser.add_argument("--delay", type=float, default=0.5, help="Minimum delay in seconds between requests.")
    parser.add_argument("--timeout", type=float, default=30.0, help="HTTP timeout in seconds.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    output_dir = Path(args.output)
    cache_dir = Path(args.cache)
    return generate_data(
        output_dir=output_dir,
        cache_dir=cache_dir,
        refresh=bool(args.refresh),
        delay=max(0.0, float(args.delay)),
        timeout=max(1.0, float(args.timeout)),
    )


if __name__ == "__main__":
    raise SystemExit(main())
