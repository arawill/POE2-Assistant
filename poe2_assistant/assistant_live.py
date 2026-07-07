"""Combined live assistant for currencies and ALT-hover item scanning."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .core.event_bus import EventBus
from .core.game_state import GameStateStore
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
        event_bus: EventBus | None = None,
        game_state: GameStateStore | None = None,
        console_output: bool = True,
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
        self.event_bus = event_bus
        self.game_state = game_state
        self.console_output = console_output
        self.running = False
        self._control_lock = threading.RLock()
        self.currency_paused_until = 0.0
        self.currency_pause_reason: str | None = None
        self.currency_blocked_reason: str | None = None
        self.last_currency_skip_reason: str | None = None

        self.reader: InventoryReader | None = None
        self.currency_state = InventoryScanState()
        self.last_currency_result: dict[str, int] | None = None
        self.last_currency_scan_at = 0.0
        self.context_validator: CurrencyTabValidator | None = None
        self.was_waiting_for_currency = False
        self.last_currency_context_valid: bool | None = None
        self.last_currency_status = ""
        self.last_currency_status_at = 0.0

        zones_path = Path(zones_config) if zones_config else None
        if zones_path is not None and is_unified_zones_file(zones_path):
            currency_config = zones_path
            context_config = zones_path
            item_zones = zones_path
            self._console(f"Usando zonas unificadas: {zones_path.resolve()}")

        if not self.disable_currency_watch:
            self.reader = InventoryReader(
                config_path=currency_config,
                debug=False,
                use_gpu=use_gpu,
                ocr_profile=ocr_profile,
            )
            if disable_context_validation:
                self._console("Aviso: validacion de contexto de currencies desactivada.")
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
                self._console(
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
                    self._console(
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

    def start(self) -> None:
        self.running = True
        if self.game_state is not None:
            self.game_state.set_assistant_status("running")
        self._publish("assistant_status_changed", {"status": "running"})

    def stop(self) -> None:
        self.running = False
        if self.game_state is not None:
            self.game_state.set_assistant_status("stopped")
        self._publish("assistant_status_changed", {"status": "stopped"})

    def pause_currency_scan(self, duration: float = 0.5, reason: str = "overlay_transition") -> None:
        with self._control_lock:
            self.currency_paused_until = max(self.currency_paused_until, time.perf_counter() + duration)
            self.currency_pause_reason = reason
        if self.game_state is not None:
            self.game_state.set_currency_scan_status("pausado", {"reason": reason})

    def force_next_currency_scan(self) -> None:
        with self._control_lock:
            self.last_currency_scan_at = 0.0
            self.last_currency_skip_reason = None

    def set_currency_scan_blocked(self, blocked: bool, reason: str | None = None) -> None:
        with self._control_lock:
            self.currency_blocked_reason = reason if blocked else None
            if not blocked:
                self.last_currency_skip_reason = None
        if self.game_state is not None:
            if blocked:
                self.game_state.set_currency_scan_status("overlay interfiriendo", {"reason": reason})
            else:
                self.game_state.set_currency_scan_status("leyendo", {})

    def tick(self, image: np.ndarray | None = None) -> None:
        if image is None:
            image = self.capture.grab()

        if not self.disable_currency_watch:
            self._tick_currencies(image)

        if not self.disable_item_watch and self.allowed_item_sources:
            self._tick_item_hover(image)

    def run(self) -> None:
        self.run_console()

    def run_console(self) -> None:
        self._console()
        self._console("=" * 64)
        self._console("ASSISTANT LIVE")
        self._console("-" * 64)
        self._console("Pulsa Ctrl+C para salir.")
        if not self.disable_currency_watch:
            self._console(f"Currency: activo -> {self.inventory_output.resolve()}")
        if not self.disable_item_watch and self.allowed_item_sources:
            sources = ", ".join(sorted(self.allowed_item_sources))
            self._console(f"Items ALT: activo | fuentes: {sources}")
            self._console(f"Item JSON: {self.item_output.resolve()}")
            self._console(f"Resumen TXT: {self.item_summary_output.resolve()}")
            self._console(f"Historial JSONL: {self.item_history_output.resolve()}")
        self._console("=" * 64)
        self.start()

        try:
            while self.running:
                started = time.perf_counter()
                self.tick()

                elapsed = time.perf_counter() - started
                time.sleep(max(0.0, self.interval - elapsed))
        except KeyboardInterrupt:
            self._console()
            self._console("Assistant live detenido.")
        finally:
            self.stop()

    def _tick_currencies(self, image: np.ndarray) -> None:
        if self.reader is None:
            return

        now = time.perf_counter()
        with self._control_lock:
            paused_until = self.currency_paused_until
            pause_reason = self.currency_pause_reason
            blocked_reason = self.currency_blocked_reason

        if blocked_reason:
            self._skip_currency_scan(blocked_reason, now)
            return

        if paused_until and now < paused_until:
            self._skip_currency_scan(pause_reason or "currency_paused", now, status="pausado")
            return

        if self.last_currency_scan_at and now - self.last_currency_scan_at < self.currency_scan_interval:
            return

        if self.context_validator is not None:
            validation = self.context_validator.validate(image)
            self._set_currency_context_state(validation.is_valid, validation.to_dict())
            if not validation.is_valid:
                self.last_currency_scan_at = now
                self.was_waiting_for_currency = True
                self._print_currency_status(
                    f"esperando pestana de currency | score {validation.score:.3f}"
                )
                return

            if self.was_waiting_for_currency:
                self._console()
                self._console(f"{time.strftime('[%H:%M:%S]')} pestana de currency detectada")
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
        if self.game_state is not None:
            self.game_state.update_currencies(results)
            self.game_state.set_currency_scan_status("leyendo", {})
        self._publish("currency_updated", results)
        self._console(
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
                self._console()
                self._console(f"Item watcher desactivado: {exc}")
                if self.game_state is not None:
                    self.game_state.add_error(str(exc), {"component": "item_watcher"})
                self._publish("error", {"message": str(exc), "component": "item_watcher"})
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
        if self.game_state is not None:
            self.game_state.set_last_item(report)
        self._publish("item_detected", report)
        self._print_item_summary(report)

    def _print_item_summary(self, report: dict[str, object]) -> None:
        summary = format_item_summary(report, output_path=self.item_output)
        self._console(summary)
        write_item_summary(
            report,
            summary_path=self.item_summary_output,
            output_path=self.item_output,
        )
        self._append_item_history(report)
        self._console(
            "Ficheros actualizados: "
            f"{self.item_output}, {self.item_summary_output}, {self.item_history_output}"
        )

    def _print_item_status(self, message: str) -> None:
        now = time.perf_counter()
        if message == self.last_item_status and now - self.last_item_status_at < 2.0:
            return
        self.last_item_status = message
        self.last_item_status_at = now
        self._console(f"{time.strftime('[%H:%M:%S]')} ITEM | {message}", flush=True)

    def _print_currency_status(self, message: str) -> None:
        now = time.perf_counter()
        if message == self.last_currency_status and now - self.last_currency_status_at < 2.5:
            return
        self.last_currency_status = message
        self.last_currency_status_at = now
        self._console(f"{time.strftime('[%H:%M:%S]')} CURRENCY | {message}", flush=True)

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

    def _skip_currency_scan(self, reason: str, now: float, status: str = "overlay interfiriendo") -> None:
        self.last_currency_scan_at = now
        if self.game_state is not None:
            self.game_state.set_currency_scan_status(status, {"reason": reason})
        if self.last_currency_skip_reason != reason:
            self.last_currency_skip_reason = reason
            self._publish("currency_scan_skipped", {"reason": reason})
            self._print_currency_status(f"{status} | {reason}")

    def _set_currency_context_state(self, is_valid: bool, details: dict[str, object]) -> None:
        if self.game_state is not None:
            self.game_state.set_currency_context_valid(is_valid, details)
        if self.last_currency_context_valid != is_valid:
            self.last_currency_context_valid = is_valid
            self._publish(
                "currency_context_changed",
                {
                    "is_valid": is_valid,
                    "details": details,
                },
            )

    def _publish(self, event_name: str, payload: object) -> None:
        if self.event_bus is not None:
            self.event_bus.publish(event_name, payload)

    def _console(self, *args: object, **kwargs: object) -> None:
        if self.console_output:
            print(*args, **kwargs)
