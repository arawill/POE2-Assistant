"""Debug artifact helpers for inventory scans."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .ocr import OCRAttempt


def safe_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", name).strip("_") or "item"


def attempt_to_dict(attempt: OCRAttempt) -> dict[str, Any]:
    data: dict[str, Any] = {
        "method": attempt.method,
        "raw_text": attempt.raw_text,
        "parsed": attempt.parsed,
        "confidence": attempt.confidence,
        "score": round(attempt.score, 4),
    }
    if attempt.image_path:
        data["image"] = attempt.image_path
    if attempt.error:
        data["error"] = attempt.error
    return data


class DebugWriter:
    def __init__(self, root_dir: str | Path = "debug", enabled: bool = False) -> None:
        self.root_dir = Path(root_dir)
        self.enabled = enabled
        if self.enabled:
            self.root_dir.mkdir(parents=True, exist_ok=True)

    def save_image(
        self,
        currency: str,
        label: str,
        image: np.ndarray,
        method: str | None = None,
    ) -> str | None:
        if not self.enabled:
            return None

        currency_dir = self.root_dir / safe_name(currency)
        currency_dir.mkdir(parents=True, exist_ok=True)

        filename_parts = [safe_name(label)]
        if method:
            filename_parts.append(safe_name(method))
        path = currency_dir / ("_".join(filename_parts) + ".png")

        cv2.imwrite(str(path), image)
        return str(path)

    def write_report(self, report: dict[str, Any]) -> Path | None:
        if not self.enabled:
            return None

        path = self.root_dir / "debug_report.json"
        with path.open("w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, ensure_ascii=False)
            file.write("\n")
        return path
