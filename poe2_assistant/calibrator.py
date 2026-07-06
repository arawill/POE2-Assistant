"""Manual ROI calibrator for fixed inventory screenshots."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .config import ConfigError, ROI, clamp_roi, load_zones, save_zones
from .context_validator import DEFAULT_CONTEXT_ZONE_NAMES
from .currency import DEFAULT_CURRENCY_LIST
from .item_zone_validator import DEFAULT_ITEM_ZONE_NAMES


WINDOW_NAME = "POE2 Assistant - Calibrador"


class InventoryCalibrator:
    def __init__(
        self,
        image_path: str | Path = "data/inventario.png",
        config_path: str | Path = "data/config_zonas.json",
        currencies: list[str] | None = None,
        fullscreen: bool = True,
        config_section: str | None = None,
    ) -> None:
        self.image_path = Path(image_path)
        self.config_path = Path(config_path)
        self.currencies = currencies or DEFAULT_CURRENCY_LIST
        self.fullscreen = fullscreen
        self.config_section = config_section

        self.image = cv2.imread(str(self.image_path))
        if self.image is None:
            raise FileNotFoundError(f"No se pudo abrir la imagen: {self.image_path}")

        self.zones: dict[str, ROI] = load_zones(
            self.config_path,
            image_shape=self.image.shape,
            strict=False,
            section=self.config_section,
        )
        self.current_index = 0
        self.current_rect: ROI | None = None
        self.display_image: np.ndarray = self.image.copy()
        self.drawing = False
        self.start_x = 0
        self.start_y = 0

    @property
    def current_currency(self) -> str:
        return self.currencies[self.current_index]

    def run(self) -> None:
        cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
        if self.fullscreen:
            cv2.setWindowProperty(
                WINDOW_NAME,
                cv2.WND_PROP_FULLSCREEN,
                cv2.WINDOW_FULLSCREEN,
            )
        cv2.setMouseCallback(WINDOW_NAME, self._mouse_callback)

        while 0 <= self.current_index < len(self.currencies):
            self._load_current_rect()
            self._redraw()
            key = cv2.waitKeyEx(20)
            self._handle_key(key)

        cv2.destroyAllWindows()
        print()
        print("Calibracion completada.")
        print(f"Configuracion guardada en {self.config_path}")

    def _load_current_rect(self) -> None:
        self.current_rect = self.zones.get(self.current_currency)

    def _save(self) -> None:
        save_zones(self.config_path, self.zones, section=self.config_section)

    def _set_current_rect(self, coords: list[int] | tuple[int, int, int, int]) -> None:
        try:
            self.current_rect = clamp_roi(coords, self.image.shape)
        except ConfigError as exc:
            print(f"ROI ignorada para {self.current_currency}: {exc}")
            return

        self.zones[self.current_currency] = self.current_rect
        self._save()
        print(f"{self.current_currency}: ROI guardada {list(self.current_rect)}")

    def _delete_current_rect(self) -> None:
        if self.current_currency in self.zones:
            del self.zones[self.current_currency]
            self._save()
            print(f"{self.current_currency}: ROI borrada")
        self.current_rect = None
        self._redraw()

    def _next(self) -> None:
        self.current_index = min(len(self.currencies), self.current_index + 1)

    def _previous(self) -> None:
        self.current_index = max(0, self.current_index - 1)

    def _handle_key(self, key: int) -> None:
        if key < 0:
            return

        low_byte = key & 0xFF
        char = chr(low_byte).lower() if 0 <= low_byte <= 255 else ""

        if key in {13, 10}:  # Enter
            if self.current_rect is not None:
                self.zones[self.current_currency] = self.current_rect
                self._save()
            else:
                print(f"{self.current_currency}: sin ROI, avanzando sin guardar")
            self._next()
        elif key in {8, 2424832} or char == "p":  # Backspace or left arrow
            self._previous()
        elif key in {32, 2555904} or char == "n":  # Space or right arrow
            self._next()
        elif key in {3014656, 65535} or char in {"d", "r"}:  # Delete, d, r
            self._delete_current_rect()
        elif key == 27 or char == "q":  # Esc or q
            self.current_index = len(self.currencies)

    def _redraw(self, temporary_rect: ROI | None = None) -> None:
        self.display_image = self.image.copy()
        rect = temporary_rect or self.current_rect
        currency = self.current_currency
        has_saved_roi = currency in self.zones
        status = "ROI guardada" if has_saved_roi else "sin ROI"

        cv2.putText(
            self.display_image,
            f"{self.current_index + 1}/{len(self.currencies)} - {currency}",
            (20, 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 255, 255),
            2,
        )
        cv2.putText(
            self.display_image,
            status,
            (20, 82),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 255, 0) if has_saved_roi else (0, 180, 255),
            2,
        )
        cv2.putText(
            self.display_image,
            "ENTER guardar/siguiente | SPACE saltar | BACKSPACE anterior | D/R borrar | ESC salir",
            (20, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 255, 255),
            2,
        )

        if rect is not None:
            x1, y1, x2, y2 = rect
            cv2.rectangle(
                self.display_image,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2,
            )

        cv2.imshow(WINDOW_NAME, self.display_image)

    def _mouse_callback(self, event: int, x: int, y: int, flags: int, param: object) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            self.drawing = True
            self.start_x = x
            self.start_y = y

        elif event == cv2.EVENT_MOUSEMOVE and self.drawing:
            x1, y1 = min(self.start_x, x), min(self.start_y, y)
            x2, y2 = max(self.start_x, x), max(self.start_y, y)
            try:
                temp_rect = clamp_roi((x1, y1, x2, y2), self.image.shape)
            except ConfigError:
                return
            self._redraw(temporary_rect=temp_rect)

        elif event == cv2.EVENT_LBUTTONUP:
            self.drawing = False
            x1, y1 = min(self.start_x, x), min(self.start_y, y)
            x2, y2 = max(self.start_x, x), max(self.start_y, y)
            self._set_current_rect([x1, y1, x2, y2])
            self._redraw()


def run_calibrator(
    image_path: str | Path = "data/inventario.png",
    config_path: str | Path = "data/config_zonas.json",
    fullscreen: bool = True,
) -> None:
    calibrator = InventoryCalibrator(
        image_path=image_path,
        config_path=config_path,
        fullscreen=fullscreen,
    )
    calibrator.run()


def run_context_calibrator(
    image_path: str | Path = "data/inventario.png",
    config_path: str | Path = "data/context_zones.json",
    fullscreen: bool = True,
) -> None:
    calibrator = InventoryCalibrator(
        image_path=image_path,
        config_path=config_path,
        currencies=DEFAULT_CONTEXT_ZONE_NAMES,
        fullscreen=fullscreen,
    )
    calibrator.zones = {
        name: roi
        for name, roi in calibrator.zones.items()
        if name in DEFAULT_CONTEXT_ZONE_NAMES
    }
    calibrator.run()


def run_item_zones_calibrator(
    image_path: str | Path = "data/screen_items.png",
    config_path: str | Path = "data/item_zones.json",
    fullscreen: bool = True,
) -> None:
    calibrator = InventoryCalibrator(
        image_path=image_path,
        config_path=config_path,
        currencies=DEFAULT_ITEM_ZONE_NAMES,
        fullscreen=fullscreen,
    )
    calibrator.zones = {
        name: roi
        for name, roi in calibrator.zones.items()
        if name in DEFAULT_ITEM_ZONE_NAMES
    }
    calibrator.run()
