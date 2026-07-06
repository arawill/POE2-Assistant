"""Looped screen scanner for current-screen inventory reads."""

from __future__ import annotations

import time
from pathlib import Path

from .context_validator import ContextValidationError, CurrencyTabValidator
from .currency_summary import format_currency_summary
from .inventory_reader import InventoryReader, InventoryScanState
from .screen_capture import ScreenCapture, ScreenRegion


class LiveInventoryScanner:
    def __init__(
        self,
        config_path: str | Path = "data/config_zonas.json",
        output_path: str | Path = "inventory_report.json",
        monitor: int = 1,
        region: ScreenRegion | None = None,
        interval: float = 0.75,
        change_threshold: float = 2.5,
        ocr_profile: str = "fast",
        use_gpu: bool = False,
        context_config: str | Path = "data/context_zones.json",
        context_template_dir: str | Path = "data/context_templates",
        context_threshold: float = 0.80,
        disable_context_validation: bool = False,
        context_debug: bool = False,
    ) -> None:
        self.output_path = Path(output_path)
        self.interval = max(0.05, interval)
        self.change_threshold = change_threshold
        self.capture = ScreenCapture(monitor=monitor, region=region)
        self.reader = InventoryReader(
            config_path=config_path,
            debug=False,
            use_gpu=use_gpu,
            ocr_profile=ocr_profile,
        )
        self.state = InventoryScanState()
        self.last_printed: dict[str, int] | None = None
        self.context_validator: CurrencyTabValidator | None = None
        self.was_waiting_for_context = False

        if disable_context_validation:
            print("Aviso: validacion de contexto desactivada.")
        else:
            try:
                self.context_validator = CurrencyTabValidator(
                    context_config=context_config,
                    template_dir=context_template_dir,
                    threshold=context_threshold,
                    debug=context_debug,
                )
            except ContextValidationError as exc:
                raise ContextValidationError(
                    f"{exc} Usa --disable-context-validation si quieres ejecutar sin proteccion."
                ) from exc

    def run(self) -> None:
        print("Escaneo en vivo iniciado. Pulsa Ctrl+C para salir.")
        print("Consejo: calibra usando una captura con la misma region/monitor.")
        if self.context_validator is not None:
            print("Validacion de contexto activa.")

        try:
            while True:
                started = time.perf_counter()
                image = self.capture.grab()

                if self.context_validator is not None:
                    validation = self.context_validator.validate(image)
                    if not validation.is_valid:
                        self.was_waiting_for_context = True
                        print(
                            f"\r{time.strftime('[%H:%M:%S]')} esperando pestaña de currency "
                            f"(score={validation.score:.3f})",
                            end="",
                            flush=True,
                        )
                        elapsed = time.perf_counter() - started
                        time.sleep(max(0.0, self.interval - elapsed))
                        continue

                    if self.was_waiting_for_context:
                        print()
                        print(f"{time.strftime('[%H:%M:%S]')} pestaña de currency detectada")
                        self.was_waiting_for_context = False

                results = self.reader.scan_image(
                    image=image,
                    verbose=False,
                    scan_state=self.state,
                    change_threshold=self.change_threshold,
                )

                if results != self.last_printed:
                    self.reader.write_inventory_report(results, self.output_path)
                    previous = self.last_printed
                    self.last_printed = dict(results)
                    print(
                        format_currency_summary(
                            results,
                            previous=previous,
                            output_path=self.output_path,
                            rescanned=self.state.rescanned,
                            reused=self.state.reused,
                        )
                    )
                else:
                    print(
                        f"\r{time.strftime('[%H:%M:%S]')} sin cambios "
                        f"({self.state.reused} ROIs reutilizadas)",
                        end="",
                        flush=True,
                    )

                elapsed = time.perf_counter() - started
                time.sleep(max(0.0, self.interval - elapsed))
        except KeyboardInterrupt:
            print()
            print("Escaneo en vivo detenido.")
