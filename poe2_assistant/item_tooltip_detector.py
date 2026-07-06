"""Detect item tooltip rectangles in screenshots."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .screen_capture import ScreenRegion


class TooltipDetectionError(RuntimeError):
    """Raised when no item tooltip can be detected."""


@dataclass(frozen=True)
class TooltipDetectionResult:
    bbox: tuple[int, int, int, int]
    tooltip_image: np.ndarray


def _bbox_from_region(region: ScreenRegion) -> tuple[int, int, int, int]:
    return (region.left, region.top, region.left + region.width, region.top + region.height)


def _crop_bbox(image: np.ndarray, bbox: tuple[int, int, int, int]) -> np.ndarray:
    x1, y1, x2, y2 = bbox
    return image[y1:y2, x1:x2]


def detect_tooltip(
    image: np.ndarray,
    tooltip_region: ScreenRegion | None = None,
    debug: bool = False,
    debug_dir: str | Path = "debug/item_tooltip",
) -> TooltipDetectionResult:
    """Detect a dark tooltip box or use a manually supplied region."""

    debug_path = Path(debug_dir)
    if debug:
        debug_path.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(debug_path / "original_screen.png"), image)

    if tooltip_region is not None:
        bbox = _bbox_from_region(tooltip_region)
        tooltip = _crop_bbox(image, bbox)
        if tooltip.size == 0:
            raise TooltipDetectionError("La region manual del tooltip esta vacia.")
        if debug:
            _save_debug_detection(image, bbox, tooltip, debug_path)
        return TooltipDetectionResult(bbox=bbox, tooltip_image=tooltip)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    dark_mask = cv2.inRange(gray, 0, 75)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (13, 13))
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, kernel)
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    height, width = image.shape[:2]
    image_area = height * width
    candidates: list[tuple[float, tuple[int, int, int, int]]] = []

    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = w * h
        if area < image_area * 0.015:
            continue
        if w < 220 or h < 160:
            continue
        if w > width * 0.9 or h > height * 0.95:
            continue
        aspect = w / max(1, h)
        if aspect < 0.35 or aspect > 2.4:
            continue

        fill_ratio = cv2.contourArea(contour) / max(1, area)
        score = area * fill_ratio
        candidates.append((score, (x, y, x + w, y + h)))

    if not candidates:
        raise TooltipDetectionError(
            "No se detectó tooltip de item. Haz hover sobre un item e inténtalo de nuevo."
        )

    _, bbox = max(candidates, key=lambda item: item[0])
    tooltip = _crop_bbox(image, bbox)
    if debug:
        _save_debug_detection(image, bbox, tooltip, debug_path)

    return TooltipDetectionResult(bbox=bbox, tooltip_image=tooltip)


def _save_debug_detection(
    image: np.ndarray,
    bbox: tuple[int, int, int, int],
    tooltip: np.ndarray,
    debug_path: Path,
) -> None:
    x1, y1, x2, y2 = bbox
    annotated = image.copy()
    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
    cv2.imwrite(str(debug_path / "screen_with_bbox.png"), annotated)
    cv2.imwrite(str(debug_path / "detected_tooltip.png"), tooltip)
