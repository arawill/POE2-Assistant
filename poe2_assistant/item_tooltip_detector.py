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
    prefer_point: tuple[int, int] | None = None,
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
    height, width = image.shape[:2]
    image_area = height * width
    candidates: list[tuple[float, tuple[int, int, int, int]]] = []

    for threshold, close_size, min_area_ratio in (
        (75, 13, 0.006),
        (95, 17, 0.004),
        (115, 25, 0.003),
    ):
        dark_mask = cv2.inRange(gray, 0, threshold)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (close_size, close_size))
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, kernel)
        dark_mask = cv2.dilate(
            dark_mask,
            cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)),
        )

        contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            area = w * h
            if area < image_area * min_area_ratio:
                continue
            if w < 170 or h < 110:
                continue
            if w > width * 0.72 or h > height * 0.92:
                continue
            aspect = w / max(1, h)
            if aspect < 0.25 or aspect > 2.8:
                continue

            bbox = (x, y, x + w, y + h)
            if (
                prefer_point is not None
                and _contains_point(bbox, prefer_point)
                and area > image_area * 0.16
            ):
                continue

            crop = gray[y : y + h, x : x + w]
            fill_ratio = cv2.contourArea(contour) / max(1, area)
            darkness = 1.0 - (float(crop.mean()) / 255.0)
            size_score = min(1.0, area / max(1.0, image_area * 0.07))
            distance_score = _distance_score(bbox, prefer_point, image.shape)
            score = (
                (fill_ratio * 0.25)
                + (darkness * 0.30)
                + (size_score * 0.20)
                + (distance_score * 0.25)
            )
            candidates.append((score, bbox))

    if not candidates:
        if debug:
            cv2.imwrite(str(debug_path / "tooltip_detection_failed.png"), image)
        raise TooltipDetectionError(
            "No se detecto tooltip de item. Haz hover sobre un item e intentalo de nuevo."
        )

    _, bbox = max(candidates, key=lambda item: item[0])
    tooltip = _crop_bbox(image, bbox)
    if debug:
        _save_debug_detection(image, bbox, tooltip, debug_path)

    return TooltipDetectionResult(bbox=bbox, tooltip_image=tooltip)


def _contains_point(bbox: tuple[int, int, int, int], point: tuple[int, int]) -> bool:
    x1, y1, x2, y2 = bbox
    x, y = point
    return x1 <= x <= x2 and y1 <= y <= y2


def _distance_score(
    bbox: tuple[int, int, int, int],
    point: tuple[int, int] | None,
    image_shape: tuple[int, ...],
) -> float:
    if point is None:
        return 0.65

    x1, y1, x2, y2 = bbox
    center_x = (x1 + x2) / 2.0
    center_y = (y1 + y2) / 2.0
    px, py = point
    distance = ((center_x - px) ** 2 + (center_y - py) ** 2) ** 0.5
    height, width = image_shape[:2]
    max_distance = ((width * 0.55) ** 2 + (height * 0.55) ** 2) ** 0.5
    return max(0.0, min(1.0, 1.0 - (distance / max_distance)))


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
