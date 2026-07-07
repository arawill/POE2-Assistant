"""Backward-compatible import for the simplified Clanker state."""

from __future__ import annotations

from .app_state import AppState


class GameStateStore(AppState):
    """Compatibility name kept for existing imports and tests."""

