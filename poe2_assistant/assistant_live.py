"""Combined live assistant for currencies and ALT-hover item scanning."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .context_validator import CurrencyTabValidator
from .currency_summary import format_currency_summary
from .input_state import InputStateError, get_mouse_position, is_alt_pressed
from .inventory_reader import InventoryReader, InventoryScanState
from .item_scanner import ItemScanner
from .item_summary import format_item_summary, write_item_summary
from .item_tooltip_detector import TooltipDetectionError, detect_tooltip
from .item_zone_validator import ItemZoneValidator, parse_item_sources
from .screen_capture import ScreenCapture, ScreenRegion
from .zones_config import is_unified_zones_file


def _tooltip_hash(tooltip_image: np.ndarray) -> str:
    resized = tooltip_image
    height, width = resized.shape[:2]
    if width > 320:
        scale = 320 / width
        resized = cv2.resize(
            resized,
            (320, max(1, int(round(height * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    return hashlib.sha1(resized.tobytes()).hexdigest()


def _screen_region_from_bbox(bbox: tuple[int, int, int, int]) -> ScreenRegion:
    x1, y1, x2, y2 = bbox
    return ScreenRegion(left=x1, top=y1, width=x2 - x1, height=y2 - y1)


class AssistantLive:
    def __init__(
        self,
        monitor: int = 1,
        region: ScreenRegion | None = None,
        interval: float = 0.75,
        currency_scan_interval: float = 1.5,
        currency_config: str | Path = "data/config_zonas.json",
        inventory_output: str | Path = "inventory_report.json",
        context_config: str | Path = "data/context_zones.json",
        context_template_dir: str | Path = "data/context_templates",
        context_threshold: float = 0.80,
        disable_context_validation: bool = False,
        item_zones: str | Path = "data/item_zones.json",
        item_sources: str = "equipped",
        item_output: str | Path = "item_report.json",
        item_summary_output: str | Path = "item_summary.txt",
        item_history_output: str | Path = "item_history.jsonl",
        zones_config: str | Path | None = "data/zones.json",
        mods_dir: str | Path = "data/mods",
        base_types_path: str | Path = "data/items/base_types.json",
        item_scan_cooldown: float = 1.0,
        disable_currency_watch: bool = False,
        disable_item_watch: bool = False,
        tooltip_region: ScreenRegion | None = None,
        change_threshold: float = 2.5,
        ocr_profile: str = "fast",
        use_gpu: bool = False,
        debug: bool = False,
        debug_dir: str | Path = "debug/assistant_live",
    ) -> None:
        self.capture = ScreenCapture(monitor=monitor, region=region)
        self.interval = max(0.05, interval)
        self.currency_scan_interval = max(0.2, currency_scan_interval)
        self.inventory_output = Path(inventory_output)
        self.item_output = Path(item_output)
        self.item_summary_output = Path(item_summary_output)
        self.item_history_output = Path(item_history_output)
        self.item_scan_cooldown = max(0.1, item_scan_cooldown)
        self.disable_currency_watch = disable_currency_watch
        self.disable_item_watch = disable_item_watch
        self.tooltip_region = tooltip_region
        self.change_threshold = change_threshold
        self.debug = debug
        self.debug_dir = Path(debug_dir)

        self.reader: InventoryReader | None = None
        self.currency_state = InventoryScanState()
        self.last_currency_result: dict[str, int] | None = None
        self.last_currency_scan_at = 0.0
        self.context_validator: CurrencyTabValidator | None = None
        self.was_waiting_for_currency = False
        self.last_currency_status = ""
        self.last_currency_status_at = 0.0

        zones_path = Path(zones_config) if zones_config else None
        if zones_path is not None and is_unified_zones_file(zones_path):
            currency_config = zones_path
            context_config = zones_path
            item_zones = zones_path
            print(f"Usando zonas unificadas: {zones_path.resolve()}")

        if not self.disable_currency_watch:
            self.reader = InventoryReader(
                config_path=currency_config,
                debug=False,
                use_gpu=use_gpu,
                ocr_profile=ocr_profile,
            )
            if disable_context_validation:
                print("Aviso: validacion de contexto de currencies desactivada.")
            else:
                self.context_validator = CurrencyTabValidator(
                    context_config=context_config,
                    template_dir=context_template_dir,
                    threshold=context_threshold,
                    debug=debug,
                    debug_dir=self.debug_dir / "context",
                )

        self.allowed_item_sources = parse_item_sources(item_sources)
        self.item_zone_validator: ItemZoneValidator | None = None
        self.item_scanner: ItemScanner | None = None
        self.last_tooltip_hash: str | None = None
        self.last_item_scan_at = 0.0
        self.last_item_status = ""
        self.last_item_status_at = 0.0
        self.input_error_printed = False

        if not self.disable_item_watch and self.allowed_item_sources:
            zones_path = Path(item_zones)
            if not zones_path.exists():
                print(
                    "Aviso: zonas de items no configuradas. Ejecuta "
                    "calibrate-item-zones. Item watch queda desactivado."
                )
                self.disable_item_watch = True
            else:
                self.item_zone_validator = ItemZoneValidator(
                    config_path=zones_path,
                    allowed_sources=self.allowed_item_sources,
                )
                if not self.item_zone_validator.has_zones:
                    print(
                        "Aviso: data/item_zones.json no contiene zonas validas. "
                        "Item watch queda desactivado."
                    )
                    self.disable_item_watch = True
                else:
                    self.item_scanner = ItemScanner(
                        mods_dir=mods_dir,
                        base_types_path=base_types_path,
                        use_gpu=use_gpu,
                    )

    def run(self) -> None:
        print()
        print("=" * 64)
        print("ASSISTANT LIVE")
        print("-" * 64)
        print("Pulsa Ctrl+C para salir.")
        if not self.disable_currency_watch:
            print(f"Currency: activo -> {self.inventory_output.resolve()}")
        if not self.disable_item_watch and self.allowed_item_sources:
            sources = ", ".join(sorted(self.allowed_item_sources))
            print(f"Items ALT: activo | fuentes: {sources}")
            print(f"Item JSON: {self.item_output.resolve()}")
            print(f"Resumen TXT: {self.item_summary_output.resolve()}")
            print(f"Historial JSONL: {self.item_history_output.resolve()}")
        print("=" * 64)

        try:
            while True:
                started = time.perf_counter()
                image = self.capture.grab()

                if not self.disable_currency_watch:
                    self._tick_currencies(image)

                if not self.disable_item_watch and self.allowed_item_sources:
                    self._tick_item_hover(image)

                elapsed = time.perf_counter() - started
                time.sleep(max(0.0, self.interval - elapsed))
        except KeyboardInterrupt:
            print()
            print("Assistant live detenido.")

    def _tick_currencies(self, image: np.ndarray) -> None:
        if self.reader is None:
            return

        now = time.perf_counter()
        if self.last_currency_scan_at and now - self.last_currency_scan_at < self.currency_scan_interval:
            return

        if self.context_validator is not None:
            validation = self.context_validator.validate(image)
            if not validation.is_valid:
                self.last_currency_scan_at = now
                self.was_waiting_for_currency = True
                self._print_currency_status(
                    f"esperando pestana de currency | score {validation.score:.3f}"
                )
                return

            if self.was_waiting_for_currency:
                print()
                print(f"{time.strftime('[%H:%M:%S]')} pestana de currency detectada")
                self.was_waiting_for_currency = False

        results = self.reader.scan_image(
            image=image,
            verbose=False,
            scan_state=self.currency_state,
            change_threshold=self.change_threshold,
        )
        self.last_currency_scan_at = now
        if results == self.last_currency_result:
            return

        previous = self.last_currency_result
        self.reader.write_inventory_report(results, self.inventory_output)
        self.last_currency_result = dict(results)
        print(
            format_currency_summary(
                results,
                previous=previous,
                output_path=self.inventory_output,
                rescanned=self.currency_state.rescanned,
                reused=self.currency_state.reused,
            )
        )

    def _tick_item_hover(self, image: np.ndarray) -> None:
        if self.item_zone_validator is None or self.item_scanner is None:
            return

        try:
            if not is_alt_pressed():
                return
            mouse_screen = get_mouse_position()
        except InputStateError as exc:
            if not self.input_error_printed:
                print()
                print(f"Item watcher desactivado: {exc}")
                self.input_error_printed = True
            self.disable_item_watch = True
            return

        mouse_image = self.capture.screen_to_image_position(mouse_screen)
        zone = self.item_zone_validator.validate(mouse_image)
        if not zone.allowed:
            if zone.detected_source:
                self._print_item_status(
                    f"ALT sobre {zone.detected_source}, pero no esta permitido por --item-sources"
                )
            else:
                self._print_item_status("ALT detectado fuera de zonas de item")
            return

        now = time.perf_counter()
        if now - self.last_item_scan_at < self.item_scan_cooldown:
            return

        try:
            detection = detect_tooltip(
                image,
                tooltip_region=self.tooltip_region,
                prefer_point=mouse_image,
                debug=self.debug,
                debug_dir=self.debug_dir / "item_tooltip",
            )
        except TooltipDetectionError:
            self._print_item_status(
                "zona valida con ALT, pero no veo tooltip | no se guarda item_report.json"
            )
            return

        current_hash = _tooltip_hash(detection.tooltip_image)
        if current_hash == self.last_tooltip_hash:
            self.last_item_scan_at = now
            self._print_item_status("mismo tooltip | sin cambios | no se reescribe")
            return

        source = zone.item_source or "unknown"
        report = self.item_scanner.scan_image(
            image=image,
            source_mode="hover",
            image_path=None,
            output_path=self.item_output,
            tooltip_region=_screen_region_from_bbox(detection.bbox),
            debug=self.debug,
            debug_dir=self.debug_dir / "item_tooltip",
            source_metadata={
                "item_source": source,
                "owned": source in {"equipped", "inventory", "stash"},
                "mouse_position": [mouse_screen[0], mouse_screen[1]],
            },
        )
        self.last_tooltip_hash = current_hash
        self.last_item_scan_at = now
        self._print_item_summary(report)

    def _print_item_summary(self, report: dict[str, object]) -> None:
        summary = format_item_summary(report, output_path=self.item_output)
        print(summary)
        write_item_summary(
            report,
            summary_path=self.item_summary_output,
            output_path=self.item_output,
        )
        self._append_item_history(report)
        print(
            "Ficheros actualizados: "
            f"{self.item_output}, {self.item_summary_output}, {self.item_history_output}"
        )

    def _print_item_status(self, message: str) -> None:
        now = time.perf_counter()
        if message == self.last_item_status and now - self.last_item_status_at < 2.0:
            return
        self.last_item_status = message
        self.last_item_status_at = now
        print(f"{time.strftime('[%H:%M:%S]')} ITEM | {message}", flush=True)

    def _print_currency_status(self, message: str) -> None:
        now = time.perf_counter()
        if message == self.last_currency_status and now - self.last_currency_status_at < 2.5:
            return
        self.last_currency_status = message
        self.last_currency_status_at = now
        print(f"{time.strftime('[%H:%M:%S]')} CURRENCY | {message}", flush=True)

    def _append_item_history(self, report: dict[str, object]) -> None:
        if self.item_history_output.parent != Path("."):
            self.item_history_output.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "report": report,
        }
        with self.item_history_output.open("a", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False)
            file.write("\n")
