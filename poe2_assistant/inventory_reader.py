"""High-level inventory scanning API."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2

from .config import ConfigError, load_zones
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
)


class InventoryReader:
    """Read calibrated currency amounts from a fixed inventory image."""

    def __init__(
        self,
        config_path: str | Path = "data/config_zonas.json",
        debug: bool = False,
        debug_dir: str | Path = "debug",
        ocr_engine: Any | None = None,
        use_gpu: bool = False,
        max_digits: int = MAX_DIGITS_DEFAULT,
        max_amount: int = MAX_AMOUNT_DEFAULT,
    ) -> None:
        self.config_path = Path(config_path)
        self.debug = debug
        self.debug_writer = DebugWriter(debug_dir, enabled=debug)
        self.ocr_engine = ocr_engine
        self.use_gpu = use_gpu
        self.max_digits = max_digits
        self.max_amount = max_amount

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

        zones = load_zones(self.config_path, image_shape=image.shape, strict=False)
        if not zones:
            raise ConfigError(f"No hay zonas validas en {self.config_path}")

        results: dict[str, int] = {}
        debug_report: dict[str, Any] = {}

        if verbose:
            print()
            print("================================")
            print("ESCANEANDO INVENTARIO")
            print("================================")
            print()

        ocr_engine = self._ocr()

        for currency in ordered_currency_names(zones.keys()):
            if currency not in zones:
                continue

            roi = crop_roi(image, zones[currency])
            if roi.size == 0:
                results[currency] = 0
                continue

            amount_region = extract_amount_region(roi)
            roi_path = self.debug_writer.save_image(currency, "roi_original", roi)
            amount_region_path = self.debug_writer.save_image(
                currency,
                "amount_region",
                amount_region,
            )

            variants = generate_preprocessing_variants(amount_region)
            attempts: list[OCRAttempt] = []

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
) -> dict[str, int]:
    """Convenience API for reading an inventory image."""

    reader = InventoryReader(
        config_path=config_path,
        debug=debug,
        debug_dir=debug_dir,
        use_gpu=use_gpu,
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
) -> dict[str, int]:
    """English alias for ``leer_inventario``."""

    return leer_inventario(
        image_path=image_path,
        config_path=config_path,
        output_path=output_path,
        debug=debug,
        debug_dir=debug_dir,
        use_gpu=use_gpu,
    )
