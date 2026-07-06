"""High-level item tooltip scanner."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .affix_matcher import match_modifiers
from .item_clipboard_parser import (
    canonical_item_class_from_raw,
    parse_clipboard_item,
    raw_debug_payload,
)
from .item_clipboard_reader import ClipboardItemText
from .item_parser import parse_item_tooltip
from .item_tooltip_detector import TooltipDetectionError, detect_tooltip
from .item_tooltip_reader import ItemTooltipReader
from .mod_database import ModDatabase
from .screen_capture import ScreenCapture, ScreenRegion
from .trade_query_builder import (
    build_trade_search_candidate,
    infer_item_metadata,
    load_base_types,
)


class ItemScanner:
    def __init__(
        self,
        mods_dir: str | Path = "data/mods",
        base_types_path: str | Path = "data/items/base_types.json",
        use_gpu: bool = False,
    ) -> None:
        self.mod_database = ModDatabase.load(mods_dir)
        self.base_types = load_base_types(base_types_path)
        self.use_gpu = use_gpu
        self.tooltip_reader: ItemTooltipReader | None = None

    def _reader(self) -> ItemTooltipReader:
        if self.tooltip_reader is None:
            self.tooltip_reader = ItemTooltipReader(use_gpu=self.use_gpu)
        return self.tooltip_reader

    def scan_image_path(
        self,
        image_path: str | Path,
        output_path: str | Path = "item_report.json",
        tooltip_region: ScreenRegion | None = None,
        debug: bool = False,
        debug_dir: str | Path = "debug/item_tooltip",
        source_mode: str = "image",
        source_metadata: dict[str, object] | None = None,
    ) -> dict[str, object]:
        image_path = Path(image_path)
        if not image_path.exists():
            raise FileNotFoundError(f"No se pudo abrir la imagen: {image_path}")
        image = cv2.imread(str(image_path))
        if image is None:
            raise FileNotFoundError(f"No se pudo abrir la imagen: {image_path}")

        report = self.scan_image(
            image=image,
            source_mode=source_mode,
            image_path=str(image_path),
            output_path=output_path,
            tooltip_region=tooltip_region,
            debug=debug,
            debug_dir=debug_dir,
            source_metadata=source_metadata,
        )
        return report

    def scan_hover(
        self,
        monitor: int = 1,
        region: ScreenRegion | None = None,
        output_path: str | Path = "item_report.json",
        tooltip_region: ScreenRegion | None = None,
        debug: bool = False,
        debug_dir: str | Path = "debug/item_tooltip",
        source_metadata: dict[str, object] | None = None,
    ) -> dict[str, object]:
        capture = ScreenCapture(monitor=monitor, region=region)
        image = capture.grab()
        return self.scan_image(
            image=image,
            source_mode="hover",
            image_path=None,
            output_path=output_path,
            tooltip_region=tooltip_region,
            debug=debug,
            debug_dir=debug_dir,
            source_metadata=source_metadata,
        )

    def scan_image(
        self,
        image: np.ndarray,
        source_mode: str,
        image_path: str | None,
        output_path: str | Path,
        tooltip_region: ScreenRegion | None = None,
        debug: bool = False,
        debug_dir: str | Path = "debug/item_tooltip",
        source_metadata: dict[str, object] | None = None,
    ) -> dict[str, object]:
        debug_path = Path(debug_dir)
        if debug:
            debug_path.mkdir(parents=True, exist_ok=True)

        detection = detect_tooltip(
            image,
            tooltip_region=tooltip_region,
            debug=debug,
            debug_dir=debug_path,
        )
        if detection.tooltip_image.size == 0:
            raise TooltipDetectionError("No se detectó tooltip de item.")

        ocr_result = self._reader().read(
            detection.tooltip_image,
            debug=debug,
            debug_dir=debug_path,
        )
        parsed_item = parse_item_tooltip(ocr_result.lines)
        metadata = infer_item_metadata(parsed_item.get("base_type"), self.base_types)
        if metadata.get("canonical_base_type"):
            parsed_item["canonical_base_type"] = metadata.get("canonical_base_type")
        parsed_item["item_class"] = metadata.get("item_class")

        modifier_lines = list(parsed_item.pop("_modifier_lines", []))
        matched_mods, unmatched_mods = match_modifiers(
            modifier_lines,
            self.mod_database,
            item_class=parsed_item.get("item_class"),
        )
        parsed_item["explicit_modifiers"] = matched_mods
        parsed_item["unmatched_modifiers"] = unmatched_mods

        source: dict[str, object] = {
            "mode": source_mode,
            "image_path": image_path,
        }
        if source_metadata:
            reserved = {"mode", "image_path", "tooltip_bbox", "ocr_confidence"}
            source.update(
                {
                    key: value
                    for key, value in source_metadata.items()
                    if key not in reserved
                }
            )
        source.update(
            {
                "tooltip_bbox": list(detection.bbox),
                "ocr_confidence": ocr_result.confidence,
            }
        )

        report = {
            "source": source,
            "item": parsed_item,
            "trade_search_candidate": build_trade_search_candidate(
                parsed_item,
                trade_category=metadata.get("trade_category"),
            ),
            "raw": {
                "ocr_text": ocr_result.raw_text,
                "ocr_lines": ocr_result.lines,
            },
        }

        if debug:
            (debug_path / "parse_debug.json").write_text(
                json.dumps(
                    {
                        "modifier_lines": modifier_lines,
                        "metadata": metadata,
                        "parsed_item": parsed_item,
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (debug_path / "item_report.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        self.write_report(report, output_path)
        return report

    def scan_clipboard_text(
        self,
        clipboard_item: ClipboardItemText,
        output_path: str | Path = "item_report.json",
        raw_output_path: str | Path | None = "copied_item.txt",
    ) -> dict[str, object]:
        """Parse a POE2 Ctrl+C item copy without using OCR."""

        draft_item = parse_clipboard_item(clipboard_item.raw_text)
        metadata = infer_item_metadata(draft_item.get("base_type"), self.base_types)
        item_class = (
            metadata.get("item_class")
            or canonical_item_class_from_raw(draft_item.get("item_class_raw"))  # type: ignore[arg-type]
        )

        parsed_item = parse_clipboard_item(
            clipboard_item.raw_text,
            mod_database=self.mod_database,
            item_class=item_class if isinstance(item_class, str) else None,
        )
        if metadata.get("canonical_base_type"):
            parsed_item["canonical_base_type"] = metadata.get("canonical_base_type")
        else:
            parsed_item["canonical_base_type"] = parsed_item.get("base_type")
        parsed_item["item_class"] = item_class

        raw_output = str(raw_output_path) if raw_output_path else None
        source = {
            "mode": "clipboard",
            "copied_at": clipboard_item.copied_at,
            "copy_method": clipboard_item.copy_method,
            "raw_output": raw_output,
            "clipboard_valid": clipboard_item.valid,
        }

        report = {
            "source": source,
            "item": parsed_item,
            "trade_search_candidate": build_trade_search_candidate(
                parsed_item,
                trade_category=metadata.get("trade_category"),
            ),
            "raw": raw_debug_payload(clipboard_item.raw_text),
        }

        if raw_output_path:
            self.write_raw_clipboard_text(clipboard_item.raw_text, raw_output_path)
        self.write_report(report, output_path)
        return report

    @staticmethod
    def write_report(report: dict[str, object], output_path: str | Path) -> None:
        path = Path(output_path)
        if path.parent != Path("."):
            path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, ensure_ascii=False)
            file.write("\n")

    @staticmethod
    def write_raw_clipboard_text(raw_text: str, output_path: str | Path) -> None:
        path = Path(output_path)
        if path.parent != Path("."):
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw_text, encoding="utf-8")
