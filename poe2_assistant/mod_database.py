"""Local modifier database used before real POE2 Trade stat ids are wired in."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .item_normalizer import canonicalize_mod_text


@dataclass(frozen=True)
class ModStat:
    id: str
    canonical_name: str
    trade_stat_id: str | None
    patterns: list[str]
    item_classes: list[str]
    affix_type: str | None
    value_count: int
    tiers: list[dict[str, int]]
    source: str = "normal"
    is_desecrated: bool = False
    generation_type: str | None = None
    domain: str | None = None
    tags: list[str] | None = None


def _pattern_to_regex(pattern: str) -> re.Pattern[str]:
    escaped = re.escape(canonicalize_mod_text(pattern))
    escaped = escaped.replace(r"\#", r"([+-]?\d+(?:\.\d+)?)")
    escaped = escaped.replace(r"\ ", r"\s+")
    return re.compile(rf"^{escaped}$", re.IGNORECASE)


class ModDatabase:
    def __init__(self, stats: list[ModStat]) -> None:
        self.stats = stats
        self._compiled: list[tuple[ModStat, re.Pattern[str]]] = []
        for stat in stats:
            for pattern in stat.patterns:
                self._compiled.append((stat, _pattern_to_regex(pattern)))

    @classmethod
    def load(cls, mods_dir: str | Path = "data/mods") -> "ModDatabase":
        path = Path(mods_dir)
        stats: list[ModStat] = []
        if not path.exists():
            return cls(stats)

        for json_path in sorted(path.glob("*.json")):
            with json_path.open("r", encoding="utf-8") as file:
                payload = json.load(file)
            for raw in payload.get("stats", []):
                stats.append(
                    ModStat(
                        id=str(raw["id"]),
                        canonical_name=str(raw["canonical_name"]),
                        trade_stat_id=raw.get("trade_stat_id"),
                        patterns=list(raw.get("patterns", [])),
                        item_classes=list(raw.get("item_classes", [])),
                        affix_type=raw.get("affix_type"),
                        value_count=int(raw.get("value_count", 1)),
                        tiers=list(raw.get("tiers", [])),
                        source=str(raw.get("source", "normal") or "normal"),
                        is_desecrated=bool(raw.get("is_desecrated", False)),
                        generation_type=raw.get("generation_type"),
                        domain=raw.get("domain"),
                        tags=list(raw.get("tags", [])),
                    )
                )
        return cls(stats)

    def match(
        self,
        normalized_text: str,
        item_class: str | None = None,
        source: str | None = None,
    ) -> tuple[ModStat, list[float]] | None:
        for stat, regex in self._compiled:
            if item_class and stat.item_classes and item_class not in stat.item_classes:
                continue
            if source == "desecrated" and not (stat.is_desecrated or stat.source == "desecrated"):
                continue
            if source not in {None, "unknown", "normal"} and source != "desecrated" and stat.source not in {source, "normal"}:
                continue
            match = regex.match(normalized_text)
            if not match:
                continue
            values = [float(value) for value in match.groups()]
            return stat, values
        return None


def tier_for_value(stat: ModStat, value: float | int | None) -> int | None:
    if value is None:
        return None
    for tier in stat.tiers:
        if tier["min"] <= value <= tier["max"]:
            return int(tier["tier"])
    return None
