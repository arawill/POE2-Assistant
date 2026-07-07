"""Adapter around the existing currency capture and reader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from poe2_assistant.context_validator import CurrencyTabValidator
from poe2_assistant.core.app_state import AppState
from poe2_assistant.inventory_reader import InventoryReader, InventoryScanState
from poe2_assistant.screen_capture import ScreenCapture


class CurrencyService:
    """Call the proven currency reader and store its exact result."""

    def __init__(
        self,
        reader: InventoryReader,
        capture: ScreenCapture,
        state: AppState,
        *,
        context_validator: CurrencyTabValidator | None = None,
        output_path: str | Path | None = "inventory_report.json",
        scan_state: InventoryScanState | None = None,
        change_threshold: float = 8.0,
        verbose: bool = False,
    ) -> None:
        self.reader = reader
        self.capture = capture
        self.state = state
        self.context_validator = context_validator
        self.output_path = Path(output_path) if output_path is not None else None
        self.scan_state = scan_state or InventoryScanState()
        self.change_threshold = change_threshold
        self.verbose = verbose
        self.last_result: dict[str, int] | None = None
        self.last_context: dict[str, Any] | None = None

    def scan_once(self, image: np.ndarray | None = None) -> dict[str, int] | None:
        if image is None:
            image = self.capture.grab()

        if self.context_validator is not None:
            validation = self.context_validator.validate(image)
            self.last_context = validation.to_dict()
            if not validation.is_valid:
                self.state.set_currency_status("currency tab no detectada")
                return None

        result = self.reader.scan_image(
            image=image,
            verbose=self.verbose,
            scan_state=self.scan_state,
            change_threshold=self.change_threshold,
        )

        if self.output_path is not None and result != self.last_result:
            self.reader.write_inventory_report(result, self.output_path)
        self.last_result = dict(result)
        self.state.update_currencies(result)
        return result

    def target(self) -> dict[str, int]:
        return self.capture.target()
