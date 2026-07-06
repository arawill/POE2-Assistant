"""Screen capture helpers for fixed-region inventory scanning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class ScreenRegion:
    left: int
    top: int
    width: int
    height: int

    def as_mss_dict(self) -> dict[str, int]:
        return {
            "left": self.left,
            "top": self.top,
            "width": self.width,
            "height": self.height,
        }


def parse_region(value: str | None) -> ScreenRegion | None:
    if value is None or value == "":
        return None

    parts = [part.strip() for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("La region debe tener formato x,y,w,h")

    try:
        left, top, width, height = [int(part) for part in parts]
    except ValueError as exc:
        raise ValueError("La region solo puede contener numeros enteros") from exc

    if width <= 0 or height <= 0:
        raise ValueError("La region debe tener ancho y alto positivos")

    return ScreenRegion(left=left, top=top, width=width, height=height)


class ScreenCapture:
    def __init__(self, monitor: int = 1, region: ScreenRegion | None = None) -> None:
        try:
            import mss
        except ImportError as exc:  # pragma: no cover - depends on optional dependency
            raise RuntimeError(
                "Falta la dependencia 'mss'. Instala con: python -m pip install mss"
            ) from exc

        self._mss_module = mss
        self._sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        self.monitor = monitor
        self.region = region

    def _target(self) -> dict[str, int]:
        if self.region is not None:
            return self.region.as_mss_dict()

        monitors = self._sct.monitors
        if self.monitor < 0 or self.monitor >= len(monitors):
            raise ValueError(
                f"Monitor {self.monitor} no existe. Disponibles: 0..{len(monitors) - 1}"
            )
        return monitors[self.monitor]

    def target(self) -> dict[str, int]:
        """Return the absolute desktop rectangle used for captures."""

        return dict(self._target())

    def screen_to_image_position(self, position: tuple[int, int]) -> tuple[int, int]:
        """Convert absolute desktop coordinates into capture-image coordinates."""

        target = self._target()
        return position[0] - target["left"], position[1] - target["top"]

    def grab(self) -> np.ndarray:
        """Capture the configured monitor/region as an OpenCV BGR image."""

        try:
            shot = self._sct.grab(self._target())
        except Exception as exc:  # pragma: no cover - depends on desktop session
            raise RuntimeError(
                "No se pudo capturar la pantalla. Ejecuta el comando desde una "
                "sesion de escritorio interactiva y prueba a elegir monitor/region "
                "con 'python main.py monitors'."
            ) from exc
        image = np.asarray(shot, dtype=np.uint8)
        return image[:, :, :3].copy()

    def save(self, output_path: str | Path) -> Path:
        path = Path(output_path)
        if path.parent != Path("."):
            path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), self.grab())
        return path


def list_monitors() -> list[dict[str, int | str | bool]]:
    try:
        import mss
    except ImportError as exc:  # pragma: no cover - depends on optional dependency
        raise RuntimeError(
            "Falta la dependencia 'mss'. Instala con: python -m pip install mss"
        ) from exc

    with (mss.MSS() if hasattr(mss, "MSS") else mss.mss()) as screen:
        return [dict(monitor) for monitor in screen.monitors]
