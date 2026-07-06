"""Load locally generated POE2 game data."""

from __future__ import annotations

import json
import re
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from .item_normalizer import canonicalize_mod_text


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _name_key(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"[^a-z0-9]+", "", text.casefold())


def _mod_pattern_key(text: str | None) -> str:
    if not text:
        return ""
    text = canonicalize_mod_text(text)
    text = re.sub(r"\((-?\d+(?:\.\d+)?)\s*[-–—]\s*(-?\d+(?:\.\d+)?)\)", "#", text)

    def replace_number(match: re.Match[str]) -> str:
        value = match.group(1)
        return f"{value[0]}#" if value.startswith(("+", "-")) else "#"

    text = re.sub(r"(?<![A-Za-z])([+-]?\d+(?:\.\d+)?)(?![A-Za-z])", replace_number, text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"#\s+%", "#%", text)
    return text.casefold()


class GameData:
    """Convenience loader for files generated under data/game_data."""

    def __init__(self, root: str | Path = "data/game_data") -> None:
        self.root = Path(root)
        self._bases: list[dict[str, Any]] | None = None
        self._mods: list[dict[str, Any]] | None = None

    def load_index(self) -> dict[str, Any]:
        path = self.root / "index.json"
        if not path.exists():
            return {}
        payload = _read_json(path)
        return payload if isinstance(payload, dict) else {}

    def load_bases(self) -> list[dict[str, Any]]:
        if self._bases is not None:
            return self._bases
        bases_dir = self.root / "bases"
        rows: list[dict[str, Any]] = []
        if bases_dir.exists():
            for path in sorted(bases_dir.glob("*.json")):
                payload = _read_json(path)
                if isinstance(payload, list):
                    rows.extend(row for row in payload if isinstance(row, dict))
                elif isinstance(payload, dict):
                    raw_rows = payload.get("bases", [])
                    if isinstance(raw_rows, list):
                        rows.extend(row for row in raw_rows if isinstance(row, dict))
        self._bases = rows
        return rows

    def find_base(self, name: str | None) -> dict[str, Any] | None:
        key = _name_key(name)
        if not key:
            return None
        bases = self.load_bases()
        by_key = {_name_key(str(base.get("name", ""))): base for base in bases}
        if key in by_key:
            return by_key[key]
        close = get_close_matches(key, by_key.keys(), n=1, cutoff=0.88)
        return by_key[close[0]] if close else None

    def load_mods(self) -> list[dict[str, Any]]:
        if self._mods is not None:
            return self._mods
        mods_dir = self.root / "mods"
        rows: list[dict[str, Any]] = []
        if mods_dir.exists():
            for path in sorted(mods_dir.glob("*.json")):
                payload = _read_json(path)
                if isinstance(payload, list):
                    rows.extend(row for row in payload if isinstance(row, dict))
                elif isinstance(payload, dict):
                    raw_rows = payload.get("mods", payload.get("stats", []))
                    if isinstance(raw_rows, list):
                        rows.extend(row for row in raw_rows if isinstance(row, dict))
        self._mods = rows
        return rows

    def mods_for_item_class(self, item_class: str | None) -> list[dict[str, Any]]:
        if not item_class:
            return []
        return [
            mod
            for mod in self.load_mods()
            if item_class in [str(value) for value in mod.get("item_classes", [])]
        ]

    def find_modifier_by_text(
        self,
        normalized_text: str,
        item_class: str | None = None,
    ) -> dict[str, Any] | None:
        key = _mod_pattern_key(normalized_text)
        if not key:
            return None
        candidates = self.mods_for_item_class(item_class) if item_class else self.load_mods()
        for mod in candidates:
            mod_key = _mod_pattern_key(str(mod.get("normalized_pattern") or mod.get("text") or ""))
            if mod_key == key:
                return mod
        return None

    def load_trade_stat_ids(self) -> dict[str, Any]:
        path = self.root / "trade" / "stat_ids.json"
        if not path.exists():
            return {"stats": []}
        payload = _read_json(path)
        return payload if isinstance(payload, dict) else {"stats": []}
