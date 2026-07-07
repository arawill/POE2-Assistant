"""Adapter around the protected clipboard item workflow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from poe2_assistant.core.app_state import AppState
from poe2_assistant.item_clipboard_reader import (
    ClipboardItemText,
    read_current_clipboard,
    require_valid_clipboard_item,
)
from poe2_assistant.item_report_printer import write_clipboard_item_summary
from poe2_assistant.item_scanner import ItemScanner


class ItemService:
    """Read the current copied item using the existing clipboard scanner."""

    def __init__(
        self,
        scanner: ItemScanner,
        state: AppState,
        *,
        output_path: str | Path = "item_report.json",
        raw_output_path: str | Path = "copied_item.txt",
        summary_path: str | Path = "item_summary.txt",
    ) -> None:
        self.scanner = scanner
        self.state = state
        self.output_path = output_path
        self.raw_output_path = raw_output_path
        self.summary_path = summary_path

    def scan_current_clipboard(self) -> dict[str, Any]:
        clipboard_item = require_valid_clipboard_item(read_current_clipboard())
        return self.scan_clipboard_item(clipboard_item)

    def scan_clipboard_item(self, clipboard_item: ClipboardItemText) -> dict[str, Any]:
        report = self.scanner.scan_clipboard_text(
            clipboard_item,
            output_path=self.output_path,
            raw_output_path=self.raw_output_path,
        )
        write_clipboard_item_summary(
            report,
            summary_path=self.summary_path,
            output_path=self.output_path,
            raw_output_path=self.raw_output_path,
        )
        self.state.set_last_item(report)
        return report
