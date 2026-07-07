from __future__ import annotations

from poe2_assistant.game_window import (
    WindowInfo,
    detect_game_monitor,
    find_game_window,
    select_mss_monitor_for_rect,
)


class FakeBackend:
    def __init__(self, windows: list[WindowInfo]) -> None:
        self.windows = windows

    def enumerate_windows(self) -> list[WindowInfo]:
        return self.windows


MONITORS = [
    {"left": 0, "top": 0, "width": 3840, "height": 1080},
    {"left": 0, "top": 0, "width": 1920, "height": 1080},
    {"left": 1920, "top": 0, "width": 1920, "height": 1080},
]


def test_find_game_window_matches_title_case_insensitive() -> None:
    backend = FakeBackend(
        [
            WindowInfo(hwnd=1, title="Notepad", rect=(0, 0, 800, 600)),
            WindowInfo(hwnd=2, title="Path of Exile 2", rect=(1920, 0, 3840, 1080)),
        ]
    )

    window = find_game_window(["path of exile 2"], backend=backend)

    assert window is not None
    assert window.hwnd == 2


def test_select_mss_monitor_uses_largest_intersection() -> None:
    monitor = select_mss_monitor_for_rect((2000, 50, 3000, 900), MONITORS)

    assert monitor == 2


def test_detect_game_monitor_respects_override() -> None:
    result = detect_game_monitor(
        monitor_override=1,
        settings={},
        monitors=MONITORS,
        backend=FakeBackend([]),
    )

    assert result.monitor == 1
    assert result.reason == "monitor_override"


def test_detect_game_monitor_falls_back_when_window_missing() -> None:
    result = detect_game_monitor(
        monitor_override=None,
        settings={"overlay": {"monitor": 2}},
        monitors=MONITORS,
        backend=FakeBackend([]),
    )

    assert result.monitor == 2
    assert result.reason == "game_window_not_found"


def test_detect_game_monitor_detects_game_window_monitor() -> None:
    result = detect_game_monitor(
        monitor_override=None,
        settings={"game_detection": {"enabled": True, "window_title_patterns": ["PoE"]}},
        monitors=MONITORS,
        backend=FakeBackend([WindowInfo(hwnd=7, title="PoE client", rect=(1920, 0, 3840, 1080))]),
    )

    assert result.monitor == 2
    assert result.window is not None
    assert result.reason == "game_monitor_detected"
