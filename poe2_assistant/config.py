"""Load, save, and validate calibrated inventory regions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROI = tuple[int, int, int, int]


class ConfigError(ValueError):
    """Raised when the ROI configuration cannot be used."""


def validate_roi(coords: Any, image_shape: tuple[int, ...] | None = None) -> ROI:
    """Validate and normalize one ROI as ``(x1, y1, x2, y2)``.

    ``image_shape`` may be an OpenCV image shape. When provided, coordinates
    must fit inside the image.
    """

    if not isinstance(coords, (list, tuple)) or len(coords) != 4:
        raise ConfigError(f"ROI invalida: se esperaban 4 coordenadas, recibido {coords!r}")

    try:
        x1, y1, x2, y2 = (int(round(float(value))) for value in coords)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"ROI invalida: coordenadas no numericas en {coords!r}") from exc

    if x1 < 0 or y1 < 0:
        raise ConfigError(f"ROI invalida: coordenadas negativas en {coords!r}")
    if x2 <= x1 or y2 <= y1:
        raise ConfigError(f"ROI invalida: x2/y2 deben ser mayores que x1/y1 en {coords!r}")

    if image_shape is not None:
        height, width = image_shape[:2]
        if x2 > width or y2 > height:
            raise ConfigError(
                f"ROI invalida: {coords!r} queda fuera de la imagen {width}x{height}"
            )

    return x1, y1, x2, y2


def clamp_roi(coords: Any, image_shape: tuple[int, ...]) -> ROI:
    """Normalize one ROI and clamp it inside an image."""

    if not isinstance(coords, (list, tuple)) or len(coords) != 4:
        raise ConfigError(f"ROI invalida: se esperaban 4 coordenadas, recibido {coords!r}")

    height, width = image_shape[:2]
    x1, y1, x2, y2 = (int(round(float(value))) for value in coords)
    x1 = max(0, min(width - 1, x1))
    x2 = max(0, min(width, x2))
    y1 = max(0, min(height - 1, y1))
    y2 = max(0, min(height, y2))
    return validate_roi((x1, y1, x2, y2), image_shape=image_shape)


def load_zones(
    config_path: str | Path,
    image_shape: tuple[int, ...] | None = None,
    strict: bool = False,
) -> dict[str, ROI]:
    """Load calibrated zones from JSON.

    Invalid entries are skipped unless ``strict=True``.
    """

    path = Path(config_path)
    if not path.exists():
        return {}

    with path.open("r", encoding="utf-8") as file:
        raw = json.load(file)

    if not isinstance(raw, dict):
        raise ConfigError(f"La configuracion debe ser un objeto JSON: {path}")

    zones: dict[str, ROI] = {}
    for name, coords in raw.items():
        try:
            zones[str(name)] = validate_roi(coords, image_shape=image_shape)
        except ConfigError:
            if strict:
                raise

    return zones


def save_zones(config_path: str | Path, zones: dict[str, ROI | list[int]]) -> None:
    """Write ROI configuration as stable, readable JSON."""

    path = Path(config_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    normalized = {
        name: list(validate_roi(coords))
        for name, coords in zones.items()
    }

    with path.open("w", encoding="utf-8") as file:
        json.dump(normalized, file, indent=4, ensure_ascii=False)
        file.write("\n")
