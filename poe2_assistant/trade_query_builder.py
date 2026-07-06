"""Build a future POE2 Trade search candidate without calling the website."""

from __future__ import annotations

import json
from difflib import get_close_matches
from pathlib import Path


def load_base_types(path: str | Path = "data/items/base_types.json") -> dict[str, dict[str, object]]:
    base_path = Path(path)
    if not base_path.exists():
        return {}
    with base_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def infer_item_metadata(
    base_type: str | None,
    base_types: dict[str, dict[str, object]],
) -> dict[str, object | None]:
    if not base_type:
        return {
            "canonical_base_type": None,
            "item_class": None,
            "trade_category": None,
            "defence_type": None,
        }

    matched_base_type = base_type
    if matched_base_type not in base_types:
        close_matches = get_close_matches(base_type, base_types.keys(), n=1, cutoff=0.86)
        if close_matches:
            matched_base_type = close_matches[0]

    if matched_base_type in base_types:
        return {
            "canonical_base_type": matched_base_type,
            "item_class": base_types[matched_base_type].get("item_class"),
            "trade_category": base_types[matched_base_type].get("trade_category"),
            "defence_type": base_types[matched_base_type].get("defence_type"),
        }

    lower = base_type.lower()
    if any(word in lower for word in ["tiara", "helm", "helmet", "crown", "mask"]):
        return {
            "canonical_base_type": base_type,
            "item_class": "helmet",
            "trade_category": "armour.helmet",
            "defence_type": None,
        }
    if any(word in lower for word in ["robe", "mail", "vest", "body", "jacket"]):
        return {
            "canonical_base_type": base_type,
            "item_class": "body_armour",
            "trade_category": "armour.chest",
            "defence_type": None,
        }
    if any(word in lower for word in ["boots", "sandals", "greaves", "slippers"]):
        return {
            "canonical_base_type": base_type,
            "item_class": "boots",
            "trade_category": "armour.boots",
            "defence_type": None,
        }
    if any(word in lower for word in ["gloves", "mitts", "gauntlets"]):
        return {
            "canonical_base_type": base_type,
            "item_class": "gloves",
            "trade_category": "armour.gloves",
            "defence_type": None,
        }
    if "ring" in lower:
        return {
            "canonical_base_type": base_type,
            "item_class": "ring",
            "trade_category": "accessory.ring",
            "defence_type": None,
        }
    if "amulet" in lower:
        return {
            "canonical_base_type": base_type,
            "item_class": "amulet",
            "trade_category": "accessory.amulet",
            "defence_type": None,
        }
    if "belt" in lower:
        return {
            "canonical_base_type": base_type,
            "item_class": "belt",
            "trade_category": "accessory.belt",
            "defence_type": None,
        }

    return {
        "canonical_base_type": base_type,
        "item_class": None,
        "trade_category": None,
        "defence_type": None,
    }


def build_trade_search_candidate(item: dict[str, object], trade_category: str | None) -> dict[str, object]:
    defences = item.get("defences", {})
    requirements = item.get("requirements", {})
    explicit_modifiers = item.get("explicit_modifiers", [])

    return {
        "status": "draft",
        "reason": "trade ids not implemented yet",
        "query": {
            "name": None,
            "type": item.get("canonical_base_type") or item.get("base_type"),
            "category": trade_category,
            "rarity": item.get("rarity"),
            "corrupted": item.get("corrupted"),
            "item_level": {
                "min": item.get("item_level"),
                "max": None,
            },
        },
        "filters": {
            "defences": {
                "energy_shield": {
                    "min": _value_from_property(defences.get("energy_shield")) if isinstance(defences, dict) else None,
                    "max": None,
                    "enabled": False,
                },
                "armour": {
                    "min": _value_from_property(defences.get("armour")) if isinstance(defences, dict) else None,
                    "max": None,
                    "enabled": False,
                },
                "evasion": {
                    "min": _value_from_property(defences.get("evasion")) if isinstance(defences, dict) else None,
                    "max": None,
                    "enabled": False,
                },
            },
            "requirements": {
                "level": {
                    "min": None,
                    "max": requirements.get("level") if isinstance(requirements, dict) else None,
                    "enabled": False,
                }
            },
            "stats": _trade_stats_from_modifiers(explicit_modifiers),
        },
        "pricing_strategy": {
            "mode": "similar_items",
            "strict_base_type": True,
            "enabled_stats": "identified_explicit_modifiers",
            "disabled_by_default": ["defences", "requirements"],
        },
    }


def _value_from_property(value: object) -> object:
    if isinstance(value, dict):
        return value.get("value")
    return value


def _trade_stats_from_modifiers(explicit_modifiers: object) -> list[dict[str, object]]:
    if not isinstance(explicit_modifiers, list):
        return []

    trade_stats: list[dict[str, object]] = []
    for modifier in explicit_modifiers:
        if not isinstance(modifier, dict):
            continue

        nested_stats = modifier.get("stats")
        if isinstance(nested_stats, list):
            for stat in nested_stats:
                if not isinstance(stat, dict):
                    continue
                value = _first_stat_value(stat)
                trade_stats.append(
                    {
                        "id": stat.get("trade_stat_id"),
                        "internal_stat_id": stat.get("stat_id"),
                        "text": stat.get("text"),
                        "value": {
                            "min": value,
                            "max": None,
                        },
                        "enabled": True,
                        "confidence": stat.get("confidence"),
                        "source_modifier_name": modifier.get("modifier_name"),
                        "source_tier": modifier.get("tier"),
                    }
                )
            continue

        trade_stats.append(
            {
                "id": modifier.get("trade_stat_id"),
                "internal_stat_id": modifier.get("stat_id"),
                "text": modifier.get("normalized_text"),
                "value": {
                    "min": modifier.get("values", [None])[0] if modifier.get("values") else None,
                    "max": None,
                },
                "enabled": True,
                "confidence": modifier.get("confidence"),
            }
        )
    return trade_stats


def _first_stat_value(stat: dict[str, object]) -> object:
    values = stat.get("values")
    if not isinstance(values, list) or not values:
        return None
    first = values[0]
    if isinstance(first, dict):
        return first.get("value")
    return first
