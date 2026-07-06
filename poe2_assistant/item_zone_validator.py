"""Validate whether the mouse is over a calibrated item area."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import ROI, load_zones


ITEM_ZONE_TO_SOURCE = {
    "equipped_items_area": "equipped",
    "inventory_items_area": "inventory",
    "stash_items_area": "stash",
}
DEFAULT_ITEM_ZONE_NAMES = list(ITEM_ZONE_TO_SOURCE.keys())
VALID_ITEM_SOURCES = {"equipped", "inventory", "stash"}


@dataclass(frozen=True)
class ItemZoneValidationResult:
    allowed: bool
    item_source: str | None
    detected_source: str | None
    zone_name: str | None
    mouse_position: tuple[int, int]
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "item_source": self.item_source,
            "detected_source": self.detected_source,
            "zone_name": self.zone_name,
            "mouse_position": list(self.mouse_position),
            "reason": self.reason,
        }


def parse_item_sources(value: str | None) -> set[str]:
    if value is None or value.strip() == "":
        return {"equipped"}

    raw_sources = {part.strip().lower() for part in value.split(",") if part.strip()}
    if "none" in raw_sources:
        return set()
    if "all" in raw_sources:
        return set(VALID_ITEM_SOURCES)

    invalid = raw_sources - VALID_ITEM_SOURCES
    if invalid:
        valid = ", ".join(sorted(VALID_ITEM_SOURCES | {"all", "none"}))
        raise ValueError(f"item-sources invalido: {', '.join(sorted(invalid))}. Valores: {valid}")
    return raw_sources or {"equipped"}


def _contains(roi: ROI, position: tuple[int, int]) -> bool:
    x1, y1, x2, y2 = roi
    x, y = position
    return x1 <= x < x2 and y1 <= y < y2


class ItemZoneValidator:
    def __init__(
        self,
        config_path: str | Path = "data/item_zones.json",
        allowed_sources: set[str] | None = None,
    ) -> None:
        self.config_path = Path(config_path)
        self.allowed_sources = allowed_sources if allowed_sources is not None else {"equipped"}
        self.zones = {
            name: roi
            for name, roi in load_zones(self.config_path, strict=False, section="items").items()
            if name in ITEM_ZONE_TO_SOURCE
        }

    @property
    def has_zones(self) -> bool:
        return bool(self.zones)

    def validate(self, mouse_position: tuple[int, int]) -> ItemZoneValidationResult:
        for zone_name, roi in self.zones.items():
            if not _contains(roi, mouse_position):
                continue

            detected_source = ITEM_ZONE_TO_SOURCE[zone_name]
            if detected_source not in self.allowed_sources:
                return ItemZoneValidationResult(
                    allowed=False,
                    item_source=None,
                    detected_source=detected_source,
                    zone_name=zone_name,
                    mouse_position=mouse_position,
                    reason="source_not_allowed",
                )

            return ItemZoneValidationResult(
                allowed=True,
                item_source=detected_source,
                detected_source=detected_source,
                zone_name=zone_name,
                mouse_position=mouse_position,
                reason="inside_allowed_zone",
            )

        return ItemZoneValidationResult(
            allowed=False,
            item_source=None,
            detected_source=None,
            zone_name=None,
            mouse_position=mouse_position,
            reason="outside_item_zones",
        )
