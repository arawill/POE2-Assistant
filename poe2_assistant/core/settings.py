"""Load and validate Clanker settings."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


DEFAULT_SETTINGS: dict[str, Any] = {
    "assistant_name": "Clanker",
    "language": "es-ES",
    "personality": "concise",
    "overlay": {
        "enabled": True,
        "visible": True,
        "locked": True,
        "opacity": 0.9,
        "monitor": 1,
        "scale": 1.0,
        "exclude_from_capture": True,
        "position": {
            "x": None,
            "y": None,
        },
        "size": {
            "width": 760,
            "height": 620,
        },
        "hotkeys": {
            "toggle_visibility": "shift+space",
            "toggle_lock": "f8",
            "toggle_chat": "f10",
            "scan_item": "f11",
            "toggle_capture_mode": "ctrl+shift+f12",
        },
    },
    "game_detection": {
        "enabled": True,
        "window_title_patterns": [
            "Path of Exile 2",
            "Path of Exile",
        ],
    },
    "voice": {
        "enabled": False,
        "mode": "push_to_talk",
        "hotkey": "F9",
        "voice": "cedar",
        "interruptible": True,
    },
    "ai": {
        "enabled": True,
        "provider": "openai",
        "model": None,
    },
    "privacy": {
        "store_transcripts": False,
        "store_audio": False,
    },
}


def _deep_merge(defaults: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(defaults)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_settings(path: str | Path = "data/clanker_settings.json") -> dict[str, Any]:
    store = SettingsStore(path)
    return store.load()


class SettingsStore:
    def __init__(self, path: str | Path = "data/clanker_settings.json") -> None:
        self.path = Path(path)

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            settings = copy.deepcopy(DEFAULT_SETTINGS)
            self.save(settings)
            return settings

        try:
            with self.path.open("r", encoding="utf-8") as file:
                payload = json.load(file)
        except (OSError, json.JSONDecodeError):
            settings = copy.deepcopy(DEFAULT_SETTINGS)
            self.save(settings)
            return settings

        if not isinstance(payload, dict):
            settings = copy.deepcopy(DEFAULT_SETTINGS)
            self.save(settings)
            return settings
        settings = _deep_merge(DEFAULT_SETTINGS, payload)
        self.save(settings)
        return settings

    def save(self, settings: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as file:
            json.dump(settings, file, indent=2, ensure_ascii=False)
            file.write("\n")
