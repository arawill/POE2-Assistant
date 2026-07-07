"""Geometry helpers for overlay placement and OCR safety."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QGuiApplication


def load_capture_zone_rects(
    zones_path: str | Path = "data/zones.json",
    *,
    capture_target: dict[str, int] | None = None,
) -> list[QRect]:
    """Load currency/context rectangles and convert them to desktop coordinates."""

    path = Path(zones_path)
    if not path.exists():
        return []

    try:
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, json.JSONDecodeError):
        return []

    if not isinstance(payload, dict):
        return []

    left = int((capture_target or {}).get("left", 0))
    top = int((capture_target or {}).get("top", 0))
    rects: list[QRect] = []

    currency = payload.get("currency")
    if isinstance(currency, dict):
        rects.extend(_rects_from_mapping(currency, left, top))

    context = payload.get("context")
    if isinstance(context, dict):
        currency_tab = context.get("currency_tab_full")
        if _is_roi(currency_tab):
            rects.append(_rect_from_roi(currency_tab, left, top))

    if not rects:
        rects.extend(_rects_from_mapping(payload, left, top))
    return rects


def any_intersection(rect: QRect, zones: Iterable[QRect]) -> bool:
    return any(rect.intersects(zone) for zone in zones)


def is_rect_on_any_screen(rect: QRect) -> bool:
    return any(rect.intersects(screen.availableGeometry()) for screen in QGuiApplication.screens())


def clamp_rect_to_screens(rect: QRect) -> QRect:
    screens = QGuiApplication.screens()
    if not screens:
        return QRect(rect)
    union = screens[0].availableGeometry()
    for screen in screens[1:]:
        union = union.united(screen.availableGeometry())

    clamped = QRect(rect)
    if clamped.width() > union.width():
        clamped.setWidth(union.width())
    if clamped.height() > union.height():
        clamped.setHeight(union.height())

    x = min(max(clamped.x(), union.left()), union.right() - clamped.width() + 1)
    y = min(max(clamped.y(), union.top()), union.bottom() - clamped.height() + 1)
    clamped.moveTo(x, y)
    return clamped


def choose_safe_position(
    size: QSize,
    monitor_index: int,
    zones: Iterable[QRect],
    *,
    margin: int = 24,
) -> QPoint:
    screens = QGuiApplication.screens()
    if not screens:
        return QPoint(margin, margin)

    screen_index = max(0, min(max(0, monitor_index - 1), len(screens) - 1))
    screen_rect = screens[screen_index].availableGeometry()
    candidates = [
        QPoint(screen_rect.right() - size.width() - margin + 1, screen_rect.top() + margin),
        QPoint(screen_rect.left() + margin, screen_rect.top() + margin),
        QPoint(screen_rect.right() - size.width() - margin + 1, screen_rect.bottom() - size.height() - margin + 1),
        QPoint(screen_rect.left() + margin, screen_rect.bottom() - size.height() - margin + 1),
    ]
    zone_list = list(zones)
    for point in candidates:
        candidate_rect = QRect(point, size)
        if screen_rect.contains(candidate_rect) and not any_intersection(candidate_rect, zone_list):
            return point

    return clamp_rect_to_screens(QRect(candidates[0], size)).topLeft()


def _rects_from_mapping(mapping: dict[object, object], left: int, top: int) -> list[QRect]:
    rects: list[QRect] = []
    for value in mapping.values():
        if _is_roi(value):
            rects.append(_rect_from_roi(value, left, top))
    return rects


def _is_roi(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(isinstance(part, (int, float)) for part in value)
    )


def _rect_from_roi(value: object, left: int, top: int) -> QRect:
    x1, y1, x2, y2 = [int(part) for part in value]  # type: ignore[arg-type]
    return QRect(left + x1, top + y1, max(0, x2 - x1), max(0, y2 - y1))
