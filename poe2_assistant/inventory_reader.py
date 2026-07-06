"""High-level inventory scanning API."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import ConfigError, load_zones
from .config import ROI
from .currency import ordered_currency_names
from .debug_utils import DebugWriter, attempt_to_dict
from .ocr import (
    MAX_AMOUNT_DEFAULT,
    MAX_DIGITS_DEFAULT,
    OCRAttempt,
    PaddleOCREngine,
    parse_amount,
    select_best_attempt,
)
from .preprocessing import (
    crop_roi,
    extract_amount_region,
    generate_preprocessing_variants,
    image_changed,
)


def _looks_confident_for_fast(raw_text: str, confidence: float | None, parsed: int) -> bool:
    if parsed <= 0:
        return False
    if confidence is None or confidence < 0.92:
        return False
    compact = re.sub(r"\s+", "", raw_text or "")
    return bool(re.fullmatch(r"\d+", compact))


@dataclass
class InventoryScanState:
    results: dict[str, int] = field(default_factory=dict)
    amount_regions: dict[str, np.ndarray] = field(default_factory=dict)
    rescanned: int = 0
    reused: int = 0


class InventoryReader:
    """Read calibrated currency amounts from a fixed inventory image."""

    def __init__(
        self,
        config_path: str | Path = "data/config_zonas.json",
        debug: bool = False,
        debug_dir: str | Path = "debug",
        ocr_engine: Any | None = None,
        use_gpu: bool = False,
        ocr_profile: str = "accurate",
        max_digits: int = MAX_DIGITS_DEFAULT,
        max_amount: int = MAX_AMOUNT_DEFAULT,
        config_section: str = "currency",
    ) -> None:
        self.config_path = Path(config_path)
        self.debug = debug
        self.debug_writer = DebugWriter(debug_dir, enabled=debug)
        self.ocr_engine = ocr_engine
        self.use_gpu = use_gpu
        self.ocr_profile = ocr_profile
        self.max_digits = max_digits
        self.max_amount = max_amount
        self.config_section = config_section
        self._zones_cache: dict[str, ROI] | None = None

    def _zones(self, image_shape: tuple[int, ...]) -> dict[str, ROI]:
        if self._zones_cache is None:
            self._zones_cache = load_zones(
                self.config_path,
                image_shape=image_shape,
                strict=False,
                section=self.config_section,
            )
        return self._zones_cache

    def _ocr(self) -> Any:
        if self.ocr_engine is None:
            print("Inicializando PaddleOCR...")
            self.ocr_engine = PaddleOCREngine(use_gpu=self.use_gpu)
        return self.ocr_engine

    def scan_inventory(
        self,
        image_path: str | Path = "data/inventario.png",
        output_path: str | Path | None = None,
        verbose: bool = True,
    ) -> dict[str, int]:
        image_path = Path(image_path)
        image = cv2.imread(str(image_path))
        if image is None:
            raise FileNotFoundError(f"No se pudo abrir la imagen: {image_path}")

        return self.scan_image(
            image=image,
            output_path=output_path,
            verbose=verbose,
        )

    def scan_image(
        self,
        image: np.ndarray,
        output_path: str | Path | None = None,
        verbose: bool = True,
        scan_state: InventoryScanState | None = None,
        change_threshold: float | None = None,
    ) -> dict[str, int]:
        """Read inventory amounts from an already captured OpenCV BGR image."""

        zones = self._zones(image.shape)
        if not zones:
            raise ConfigError(f"No hay zonas validas en {self.config_path}")

        results: dict[str, int] = {}
        new_amount_regions: dict[str, np.ndarray] = {}
        debug_report: dict[str, Any] = {}

        if verbose:
            print()
            print("================================")
            print("ESCANEANDO INVENTARIO")
            print("================================")
            print()

        ocr_engine: Any | None = None

        for currency in ordered_currency_names(zones.keys()):
            if currency not in zones:
                continue

            roi = crop_roi(image, zones[currency])
            if roi.size == 0:
                results[currency] = 0
                continue

            amount_region = extract_amount_region(roi)
            new_amount_regions[currency] = amount_region.copy()

            if (
                scan_state is not None
                and change_threshold is not None
                and not image_changed(
                    scan_state.amount_regions.get(currency),
                    amount_region,
                    threshold=change_threshold,
                )
            ):
                results[currency] = scan_state.results.get(currency, 0)
                if self.debug:
                    debug_report[currency] = {
                        "roi": list(zones[currency]),
                        "final_amount": results[currency],
                        "reused_previous_result": True,
                    }
                continue

            roi_path = self.debug_writer.save_image(currency, "roi_original", roi)
            amount_region_path = self.debug_writer.save_image(
                currency,
                "amount_region",
                amount_region,
            )

            variants = generate_preprocessing_variants(
                amount_region,
                profile=self.ocr_profile,
            )
            attempts: list[OCRAttempt] = []
            if ocr_engine is None:
                ocr_engine = self._ocr()

            for variant in variants:
                variant_path = self.debug_writer.save_image(
                    currency,
                    "preprocessed",
                    variant.image,
                    method=variant.method,
                )
                try:
                    raw_text, confidence = ocr_engine.recognize(variant.image)
                    error = None
                except Exception as exc:  # pragma: no cover - depends on OCR runtime
                    raw_text = ""
                    confidence = None
                    error = str(exc)

                attempt = OCRAttempt(
                    method=variant.method,
                    raw_text=raw_text,
                    parsed=parse_amount(
                        raw_text,
                        max_digits=self.max_digits,
                        max_amount=self.max_amount,
                    ),
                    confidence=confidence,
                    error=error,
                    image_path=variant_path,
                )
                attempts.append(attempt)

                if self.ocr_profile == "fast" and _looks_confident_for_fast(
                    raw_text,
                    confidence,
                    attempt.parsed,
                ):
                    break

            best = select_best_attempt(
                attempts,
                max_digits=self.max_digits,
                max_amount=self.max_amount,
            )
            results[currency] = best.parsed

            if self.debug:
                debug_report[currency] = {
                    "roi": list(zones[currency]),
                    "roi_image": roi_path,
                    "amount_region_image": amount_region_path,
                    "final_amount": best.parsed,
                    "best_method": best.method,
                    "raw_text": best.raw_text,
                    "confidence": best.confidence,
                    "score": round(best.score, 4),
                    "attempts": [attempt_to_dict(attempt) for attempt in attempts],
                }

            if verbose:
                print(f"{currency:<35}: {best.parsed}")

        if scan_state is not None:
            scan_state.reused = sum(
                1
                for currency, amount in results.items()
                if scan_state.results.get(currency) == amount
                and currency in scan_state.amount_regions
                and not image_changed(
                    scan_state.amount_regions.get(currency),
                    new_amount_regions.get(currency, np.empty(0, dtype=np.uint8)),
                    threshold=change_threshold or 0,
                )
            )
            scan_state.rescanned = len(results) - scan_state.reused
            scan_state.results = dict(results)
            scan_state.amount_regions = new_amount_regions

        if output_path is not None:
            self.write_inventory_report(results, output_path)

        self.debug_writer.write_report(debug_report)
        return results

    @staticmethod
    def write_inventory_report(results: dict[str, int], output_path: str | Path) -> None:
        path = Path(output_path)
        if path.parent != Path("."):
            path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(results, file, indent=4, ensure_ascii=False)
            file.write("\n")


def leer_inventario(
    image_path: str | Path = "data/inventario.png",
    config_path: str | Path = "data/config_zonas.json",
    output_path: str | Path | None = None,
    debug: bool = False,
    debug_dir: str | Path = "debug",
    use_gpu: bool = False,
    ocr_profile: str = "accurate",
) -> dict[str, int]:
    """Convenience API for reading an inventory image."""

    reader = InventoryReader(
        config_path=config_path,
        debug=debug,
        debug_dir=debug_dir,
        use_gpu=use_gpu,
        ocr_profile=ocr_profile,
    )
    return reader.scan_inventory(
        image_path=image_path,
        output_path=output_path,
        verbose=True,
    )


def scan_inventory(
    image_path: str | Path = "data/inventario.png",
    config_path: str | Path = "data/config_zonas.json",
    output_path: str | Path | None = None,
    debug: bool = False,
    debug_dir: str | Path = "debug",
    use_gpu: bool = False,
    ocr_profile: str = "accurate",
) -> dict[str, int]:
    """English alias for ``leer_inventario``."""

    return leer_inventario(
        image_path=image_path,
        config_path=config_path,
        output_path=output_path,
        debug=debug,
        debug_dir=debug_dir,
        use_gpu=use_gpu,
        ocr_profile=ocr_profile,
    )
