"""Visual validation that the currency stash tab is currently visible."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .config import ROI, load_zones
from .preprocessing import crop_roi


CONTEXT_ZONE_NAME = "currency_tab_full"
DEFAULT_CONTEXT_ZONE_NAMES = [CONTEXT_ZONE_NAME]


class ContextValidationError(RuntimeError):
    """Raised when context validation cannot be configured."""


@dataclass(frozen=True)
class ContextValidationResult:
    is_valid: bool
    score: float
    threshold: float
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "is_valid": self.is_valid,
            "score": round(self.score, 4),
            "threshold": self.threshold,
            "reason": self.reason,
        }


def _to_gray(image: np.ndarray) -> np.ndarray:
    if len(image.shape) == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _resize_for_comparison(image: np.ndarray, max_width: int = 420) -> np.ndarray:
    height, width = image.shape[:2]
    if width <= max_width:
        return image

    scale = max_width / width
    new_size = (max_width, max(1, int(round(height * scale))))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


def _histogram_score(template: np.ndarray, current: np.ndarray) -> float:
    template_hsv = cv2.cvtColor(template, cv2.COLOR_BGR2HSV)
    current_hsv = cv2.cvtColor(current, cv2.COLOR_BGR2HSV)
    template_hist = cv2.calcHist([template_hsv], [0, 1], None, [24, 24], [0, 180, 0, 256])
    current_hist = cv2.calcHist([current_hsv], [0, 1], None, [24, 24], [0, 180, 0, 256])
    cv2.normalize(template_hist, template_hist, 0, 1, cv2.NORM_MINMAX)
    cv2.normalize(current_hist, current_hist, 0, 1, cv2.NORM_MINMAX)
    correlation = cv2.compareHist(template_hist, current_hist, cv2.HISTCMP_CORREL)
    return max(0.0, min(1.0, (float(correlation) + 1.0) / 2.0))


def _template_score(template: np.ndarray, current: np.ndarray) -> float:
    template_gray = cv2.GaussianBlur(_to_gray(template), (7, 7), 0)
    current_gray = cv2.GaussianBlur(_to_gray(current), (7, 7), 0)
    result = cv2.matchTemplate(current_gray, template_gray, cv2.TM_CCOEFF_NORMED)
    score = float(result.max())
    if math.isnan(score):
        return 0.0
    return max(0.0, min(1.0, score))


def _visual_similarity(template: np.ndarray, current: np.ndarray) -> tuple[float, np.ndarray]:
    if template.shape != current.shape:
        current = cv2.resize(
            current,
            (template.shape[1], template.shape[0]),
            interpolation=cv2.INTER_AREA,
        )

    template_small = _resize_for_comparison(template)
    current_small = _resize_for_comparison(current)
    if template_small.shape != current_small.shape:
        current_small = cv2.resize(
            current_small,
            (template_small.shape[1], template_small.shape[0]),
            interpolation=cv2.INTER_AREA,
        )

    template_gray = cv2.GaussianBlur(_to_gray(template_small), (7, 7), 0)
    current_gray = cv2.GaussianBlur(_to_gray(current_small), (7, 7), 0)
    diff = cv2.absdiff(template_gray, current_gray)
    mean_score = 1.0 - (float(diff.mean()) / 255.0)
    hist_score = _histogram_score(template_small, current_small)
    match_score = _template_score(template_small, current_small)
    score = (mean_score * 0.35) + (hist_score * 0.20) + (match_score * 0.45)
    return max(0.0, min(1.0, score)), diff


def _template_path(template_dir: str | Path) -> Path:
    return Path(template_dir) / f"{CONTEXT_ZONE_NAME}.png"


def _load_context_roi(config_path: str | Path, image_shape: tuple[int, ...] | None = None) -> ROI:
    zones = load_zones(config_path, image_shape=image_shape, strict=True, section="context")
    if CONTEXT_ZONE_NAME not in zones:
        raise ContextValidationError(
            f"Falta la zona '{CONTEXT_ZONE_NAME}' en {config_path}. "
            "Ejecuta calibrate-context."
        )
    return zones[CONTEXT_ZONE_NAME]


def build_context_templates(
    image_path: str | Path,
    config_path: str | Path = "data/context_zones.json",
    output_dir: str | Path = "data/context_templates",
) -> dict[str, str]:
    """Save the single currency-tab context template from a valid screenshot."""

    image_path = Path(image_path)
    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(f"No se pudo abrir la imagen: {image_path}")

    roi = _load_context_roi(config_path, image_shape=image.shape)
    template = crop_roi(image, roi)
    if template.size == 0:
        raise ContextValidationError(f"La zona '{CONTEXT_ZONE_NAME}' esta vacia")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = _template_path(output_dir)
    cv2.imwrite(str(path), template)
    return {CONTEXT_ZONE_NAME: str(path)}


class CurrencyTabValidator:
    """Fast single-zone validator for the POE2 currency stash tab."""

    def __init__(
        self,
        context_config: str | Path = "data/context_zones.json",
        template_dir: str | Path = "data/context_templates",
        threshold: float = 0.80,
        debug: bool = False,
        debug_dir: str | Path = "debug/context",
    ) -> None:
        self.context_config = Path(context_config)
        self.template_dir = Path(template_dir)
        self.threshold = threshold
        self.debug = debug
        self.debug_dir = Path(debug_dir)

        if not self.context_config.exists():
            raise ContextValidationError(
                "Validacion de contexto no configurada. "
                "Ejecuta calibrate-context y build-context-templates."
            )

        template_path = _template_path(self.template_dir)
        if not template_path.exists():
            raise ContextValidationError(
                "Validacion de contexto no configurada. "
                "Ejecuta calibrate-context y build-context-templates."
            )

        self.roi = _load_context_roi(self.context_config)
        self.template = cv2.imread(str(template_path))
        if self.template is None:
            raise ContextValidationError(f"No se pudo abrir la plantilla: {template_path}")

    def validate(self, image: np.ndarray) -> ContextValidationResult:
        current = crop_roi(image, self.roi)
        if current.size == 0:
            return ContextValidationResult(
                is_valid=False,
                score=0.0,
                threshold=self.threshold,
                reason="context_roi_empty",
            )

        score, diff = _visual_similarity(self.template, current)
        is_valid = score >= self.threshold
        reason = "context_match" if is_valid else "context_mismatch"

        if self.debug:
            self.debug_dir.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(self.debug_dir / f"current_{CONTEXT_ZONE_NAME}.png"), current)
            cv2.imwrite(str(self.debug_dir / f"diff_{CONTEXT_ZONE_NAME}.png"), diff)

        return ContextValidationResult(
            is_valid=is_valid,
            score=score,
            threshold=self.threshold,
            reason=reason,
        )

    @staticmethod
    def write_status(
        result: ContextValidationResult,
        output_path: str | Path = "context_status.json",
    ) -> None:
        path = Path(output_path)
        if path.parent != Path("."):
            path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(result.to_dict(), file, indent=2, ensure_ascii=False)
            file.write("\n")
