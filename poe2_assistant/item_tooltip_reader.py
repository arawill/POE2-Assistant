"""OCR reader for item tooltip screenshots."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .item_normalizer import normalize_ocr_text
from .ocr import PaddleOCREngine


@dataclass(frozen=True)
class TooltipOCRResult:
    raw_text: str
    lines: list[str]
    confidence: float | None
    preprocessed_image: np.ndarray


def preprocess_tooltip_for_ocr(tooltip: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(tooltip, cv2.COLOR_BGR2GRAY) if len(tooltip.shape) == 3 else tooltip
    gray = cv2.resize(gray, None, fx=1.75, fy=1.75, interpolation=cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    sharpened = cv2.addWeighted(enhanced, 1.5, cv2.GaussianBlur(enhanced, (0, 0), 1.2), -0.5, 0)
    return cv2.cvtColor(sharpened, cv2.COLOR_GRAY2BGR)


def _extract_line_items(result: Any) -> list[tuple[str, float | None]]:
    line_items: list[tuple[str, float | None]] = []

    def collect(node: Any) -> None:
        if isinstance(node, (list, tuple)):
            if len(node) >= 2 and isinstance(node[0], str):
                confidence = float(node[1]) if isinstance(node[1], (int, float)) else None
                line_items.append((node[0], confidence))
                return

            if (
                len(node) >= 2
                and isinstance(node[1], (list, tuple))
                and len(node[1]) >= 1
                and isinstance(node[1][0], str)
            ):
                confidence = None
                if len(node[1]) >= 2 and isinstance(node[1][1], (int, float)):
                    confidence = float(node[1][1])
                line_items.append((node[1][0], confidence))
                return

            for child in node:
                collect(child)

    collect(result)
    return line_items


class ItemTooltipReader:
    def __init__(self, use_gpu: bool = False, ocr_engine: PaddleOCREngine | None = None) -> None:
        self.ocr_engine = ocr_engine or PaddleOCREngine(use_gpu=use_gpu)

    def read(
        self,
        tooltip: np.ndarray,
        debug: bool = False,
        debug_dir: str | Path = "debug/item_tooltip",
    ) -> TooltipOCRResult:
        preprocessed = preprocess_tooltip_for_ocr(tooltip)

        try:
            raw_result = self.ocr_engine.reader.ocr(preprocessed, cls=False)
        except TypeError:
            raw_result = self.ocr_engine.reader.ocr(preprocessed)

        line_items = _extract_line_items(raw_result)
        raw_lines = [text for text, _ in line_items]
        lines = [normalize_ocr_text(line) for line in raw_lines]
        lines = [line for line in lines if line]
        confidences = [confidence for _, confidence in line_items if confidence is not None]
        confidence = sum(confidences) / len(confidences) if confidences else None
        raw_text = "\n".join(raw_lines)

        if debug:
            path = Path(debug_dir)
            path.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(path / "preprocessed.png"), preprocessed)
            (path / "ocr_raw.txt").write_text(raw_text, encoding="utf-8")
            (path / "ocr_lines.txt").write_text("\n".join(lines), encoding="utf-8")

        return TooltipOCRResult(
            raw_text=raw_text,
            lines=lines,
            confidence=confidence,
            preprocessed_image=preprocessed,
        )
