from __future__ import annotations

from poe2_assistant.core.app_state import AppState
from poe2_assistant.item_clipboard_reader import ClipboardItemText
from poe2_assistant.services.item_service import ItemService


class MockScanner:
    def __init__(self) -> None:
        self.calls = []

    def scan_clipboard_text(self, clipboard_item, output_path, raw_output_path):
        self.calls.append((clipboard_item, output_path, raw_output_path))
        return {
            "source": {"mode": "clipboard"},
            "item": {"name": "Empyrean League", "base_type": "Sandsworn Sandals"},
        }


def test_item_service_uses_existing_scanner_and_preserves_report(monkeypatch, tmp_path) -> None:
    summaries = []
    monkeypatch.setattr(
        "poe2_assistant.services.item_service.write_clipboard_item_summary",
        lambda report, **kwargs: summaries.append((report, kwargs)),
    )
    state = AppState()
    scanner = MockScanner()
    service = ItemService(
        scanner=scanner,  # type: ignore[arg-type]
        state=state,
        output_path=tmp_path / "item_report.json",
        raw_output_path=tmp_path / "copied_item.txt",
        summary_path=tmp_path / "item_summary.txt",
    )
    clipboard_item = ClipboardItemText(
        raw_text="Item Class: Boots\nRarity: Rare\n--------\nItem Level: 82",
        lines=[],
        copied_at="now",
        valid=True,
        reason=None,
        copy_method="manual_clipboard",
    )

    report = service.scan_clipboard_item(clipboard_item)

    assert scanner.calls[0][0] is clipboard_item
    assert report == state.snapshot()["last_item"]
    assert summaries[0][0] == report
