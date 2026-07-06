"""Helpers for a single unified zones file."""

from __future__ import annotations

import json
from pathlib import Path

from .config import ROI, load_zones, save_zones


DEFAULT_ZONES_PATH = "data/zones.json"


def merge_zone_files(
    output_path: str | Path = DEFAULT_ZONES_PATH,
    currency_config: str | Path = "data/config_zonas.json",
    context_config: str | Path = "data/context_zones.json",
    item_zones: str | Path = "data/item_zones.json",
) -> dict[str, dict[str, list[int]]]:
    """Merge legacy flat zone files into one nested config."""

    payload: dict[str, dict[str, list[int]]] = {
        "currency": _to_lists(load_zones(currency_config, strict=False, section="currency")),
        "context": _to_lists(load_zones(context_config, strict=False, section="context")),
        "items": _to_lists(load_zones(item_zones, strict=False, section="items")),
    }

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=4, ensure_ascii=False)
        file.write("\n")
    return payload


def _to_lists(zones: dict[str, ROI]) -> dict[str, list[int]]:
    return {name: list(roi) for name, roi in zones.items()}


def save_zone_section(
    config_path: str | Path,
    section: str,
    zones: dict[str, ROI | list[int]],
) -> None:
    save_zones(config_path, zones, section=section)


def is_unified_zones_file(path: str | Path) -> bool:
    path = Path(path)
    if not path.exists():
        return False
    try:
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(payload, dict) and any(
        isinstance(payload.get(section), dict)
        for section in ("currency", "context", "items")
    )
