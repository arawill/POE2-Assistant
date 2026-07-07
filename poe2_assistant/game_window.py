"""Detect Path of Exile windows and select a matching MSS monitor."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import platform
from dataclasses import dataclass
from typing import Protocol


LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    rect: tuple[int, int, int, int]


@dataclass(frozen=True)
class GameDetectionResult:
    monitor: int
    window: WindowInfo | None
    reason: str


class WindowBackend(Protocol):
    def enumerate_windows(self) -> list[WindowInfo]:
        ...


class Win32WindowBackend:
    """Small WinAPI wrapper kept separate from capture/OCR code."""

    def enumerate_windows(self) -> list[WindowInfo]:
        if platform.system().lower() != "windows":
            return []

        user32 = ctypes.windll.user32
        windows: list[WindowInfo] = []

        enum_proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_bool,
            ctypes.wintypes.HWND,
            ctypes.wintypes.LPARAM,
        )

        def callback(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            rect = ctypes.wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return True
            windows.append(
                WindowInfo(
                    hwnd=int(hwnd),
                    title=buffer.value,
                    rect=(int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)),
                )
            )
            return True

        user32.EnumWindows(enum_proc_type(callback), 0)
        return windows


def find_game_window(
    title_patterns: list[str],
    *,
    backend: WindowBackend | None = None,
) -> WindowInfo | None:
    backend = backend or Win32WindowBackend()
    patterns = [pattern.casefold() for pattern in title_patterns if pattern]
    for window in backend.enumerate_windows():
        title = window.title.casefold()
        if any(pattern in title for pattern in patterns):
            return window
    return None


def select_mss_monitor_for_rect(
    rect: tuple[int, int, int, int],
    monitors: list[dict[str, int | str | bool]],
) -> int | None:
    best_index: int | None = None
    best_area = 0
    for index, monitor in enumerate(monitors):
        if index == 0:
            continue
        monitor_rect = (
            int(monitor["left"]),
            int(monitor["top"]),
            int(monitor["left"]) + int(monitor["width"]),
            int(monitor["top"]) + int(monitor["height"]),
        )
        area = _intersection_area(rect, monitor_rect)
        if area > best_area:
            best_area = area
            best_index = index
    return best_index


def detect_game_monitor(
    *,
    monitor_override: int | None,
    settings: dict[str, object],
    monitors: list[dict[str, int | str | bool]],
    backend: WindowBackend | None = None,
) -> GameDetectionResult:
    if monitor_override is not None:
        return GameDetectionResult(monitor=monitor_override, window=None, reason="monitor_override")

    game_settings = settings.get("game_detection", {}) if isinstance(settings, dict) else {}
    if not isinstance(game_settings, dict) or not bool(game_settings.get("enabled", True)):
        fallback = _fallback_monitor(settings)
        return GameDetectionResult(monitor=fallback, window=None, reason="game_detection_disabled")

    patterns = game_settings.get("window_title_patterns")
    if not isinstance(patterns, list):
        patterns = ["Path of Exile 2", "Path of Exile"]
    window = find_game_window([str(pattern) for pattern in patterns], backend=backend)
    if window is None:
        fallback = _fallback_monitor(settings)
        LOGGER.warning("game_window_not_found fallback_monitor=%s", fallback)
        return GameDetectionResult(monitor=fallback, window=None, reason="game_window_not_found")

    monitor = select_mss_monitor_for_rect(window.rect, monitors)
    if monitor is None:
        fallback = _fallback_monitor(settings)
        LOGGER.warning("game_monitor_not_found fallback_monitor=%s title=%s", fallback, window.title)
        return GameDetectionResult(monitor=fallback, window=window, reason="game_monitor_not_found")
    LOGGER.info("game_monitor_detected monitor=%s title=%s", monitor, window.title)
    return GameDetectionResult(monitor=monitor, window=window, reason="game_monitor_detected")


def _fallback_monitor(settings: dict[str, object]) -> int:
    overlay = settings.get("overlay", {}) if isinstance(settings, dict) else {}
    if isinstance(overlay, dict):
        try:
            return int(overlay.get("monitor", 1) or 1)
        except (TypeError, ValueError):
            return 1
    return 1


def _intersection_area(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> int:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    width = max(0, right - left)
    height = max(0, bottom - top)
    return width * height
