"""OCR parsing, scoring, and PaddleOCR integration."""

from __future__ import annotations

import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Number
from typing import Any

import cv2
import numpy as np


MAX_AMOUNT_DEFAULT = 999_999
MAX_DIGITS_DEFAULT = 6


@dataclass
class OCRAttempt:
    method: str
    raw_text: str = ""
    parsed: int = 0
    confidence: float | None = None
    score: float = 0.0
    error: str | None = None
    image_path: str | None = None


def parse_amount(
    raw_text: str | None,
    max_digits: int = MAX_DIGITS_DEFAULT,
    max_amount: int = MAX_AMOUNT_DEFAULT,
) -> int:
    """Parse a currency amount from OCR text and return only an integer.

    The parser is intentionally strict: it keeps digits, joins split digit
    groups such as ``"1 234"``, and returns ``0`` when no plausible amount
    remains.
    """

    if raw_text is None:
        return 0

    text = str(raw_text).strip()
    if not text:
        return 0

    digit_groups = re.findall(r"\d+", text)
    if not digit_groups:
        return 0

    digits = "".join(digit_groups)
    if not digits or len(digits) > max_digits:
        return 0

    amount = int(digits.lstrip("0") or "0")
    if amount > max_amount:
        return 0

    return amount


def score_ocr_attempt(
    attempt: OCRAttempt,
    max_digits: int = MAX_DIGITS_DEFAULT,
    max_amount: int = MAX_AMOUNT_DEFAULT,
) -> float:
    """Score one OCR attempt based on confidence and text cleanliness."""

    if attempt.error:
        return -10.0

    raw = (attempt.raw_text or "").strip()
    compact = re.sub(r"\s+", "", raw)
    digits = "".join(re.findall(r"\d+", compact))
    confidence = attempt.confidence if attempt.confidence is not None else 0.55
    confidence = max(0.0, min(1.0, float(confidence)))

    if attempt.parsed <= 0:
        return 0.2 if not compact else -0.5 + confidence * 0.25

    if attempt.parsed > max_amount or len(str(attempt.parsed)) > max_digits:
        return -5.0

    digit_ratio = len(digits) / max(1, len(compact))
    letters = len(re.findall(r"[A-Za-z]", compact))

    score = 0.0
    score += confidence * 2.5
    score += digit_ratio * 2.0
    score += min(len(digits), max_digits) * 0.15

    if re.fullmatch(r"\d+", compact):
        score += 1.5
    elif re.fullmatch(r"[\d\s,._:;|/-]+", raw):
        score += 0.8

    if letters:
        score -= letters * 0.6
    if len(compact) > max_digits + 2:
        score -= (len(compact) - max_digits - 2) * 0.3

    return score


def select_best_attempt(
    attempts: list[OCRAttempt],
    max_digits: int = MAX_DIGITS_DEFAULT,
    max_amount: int = MAX_AMOUNT_DEFAULT,
) -> OCRAttempt:
    """Choose the most reliable OCR attempt using scoring plus consensus."""

    if not attempts:
        return OCRAttempt(method="none", parsed=0, raw_text="", confidence=None)

    parsed_counts: dict[int, int] = {}
    for attempt in attempts:
        if attempt.parsed > 0:
            parsed_counts[attempt.parsed] = parsed_counts.get(attempt.parsed, 0) + 1

    non_zero_count = max(1, sum(parsed_counts.values()))
    for attempt in attempts:
        base_score = score_ocr_attempt(
            attempt,
            max_digits=max_digits,
            max_amount=max_amount,
        )
        consensus_bonus = 0.0
        if attempt.parsed > 0:
            consensus_bonus = (parsed_counts.get(attempt.parsed, 0) / non_zero_count) * 1.2
        attempt.score = base_score + consensus_bonus

    return max(
        attempts,
        key=lambda item: (
            item.score,
            item.confidence if item.confidence is not None else -math.inf,
            len(str(item.parsed)) if item.parsed > 0 else 0,
        ),
    )


def _is_number(value: Any) -> bool:
    return isinstance(value, Number) and not isinstance(value, bool)


def extract_text_and_confidence(result: Any) -> tuple[str, float | None]:
    """Normalize the different result shapes returned by PaddleOCR versions."""

    found: list[tuple[str, float | None]] = []

    def append_text(text: Any, confidence: Any = None) -> None:
        if isinstance(text, (list, tuple)) and text and isinstance(text[0], str):
            text = text[0]
        if not isinstance(text, str):
            return
        parsed_confidence = float(confidence) if _is_number(confidence) else None
        found.append((text, parsed_confidence))

    def collect(node: Any) -> None:
        if node is None:
            return

        if isinstance(node, Mapping):
            if "rec_text" in node:
                append_text(node.get("rec_text"), node.get("rec_score"))
                return

            if "rec_texts" in node:
                texts = node.get("rec_texts") or []
                scores = node.get("rec_scores") or []
                if isinstance(scores, np.ndarray):
                    scores = scores.tolist()
                for index, text in enumerate(texts):
                    confidence = scores[index] if index < len(scores) else None
                    append_text(text, confidence)
                return

            for key in ("result", "results", "res"):
                if key in node:
                    collect(node[key])
            return

        if isinstance(node, (list, tuple)):
            if len(node) >= 2 and isinstance(node[0], str) and _is_number(node[1]):
                append_text(node[0], node[1])
                return

            if (
                len(node) >= 2
                and isinstance(node[1], (list, tuple))
                and len(node[1]) >= 2
                and isinstance(node[1][0], str)
                and _is_number(node[1][1])
            ):
                append_text(node[1][0], node[1][1])
                return

            for child in node:
                collect(child)

    collect(result)

    if not found:
        return "", None

    text = "".join(item[0] for item in found)
    confidences = [item[1] for item in found if item[1] is not None]
    confidence = sum(confidences) / len(confidences) if confidences else None
    return text, confidence


class PaddleOCREngine:
    """Small adapter around PaddleOCR so the rest of the code is testable."""

    def __init__(self, use_gpu: bool = False) -> None:
        self.use_gpu = use_gpu
        self.reader = self._create_reader(use_gpu=use_gpu)

    @staticmethod
    def _create_reader(use_gpu: bool) -> Any:
        # PaddleOCR on Windows can fail inside oneDNN/MKLDNN fused conv kernels
        # with "OneDnnContext does not have the input Filter". Disabling this
        # backend keeps the OCR path identical while avoiding that runtime crash.
        os.environ.setdefault("FLAGS_use_mkldnn", "0")
        os.environ.setdefault("FLAGS_use_onednn", "0")
        os.environ.setdefault("FLAGS_tracer_onednn_ops_on", "")

        try:
            import paddle

            paddle.set_flags(
                {
                    "FLAGS_use_mkldnn": False,
                    "FLAGS_use_onednn": False,
                    "FLAGS_tracer_onednn_ops_on": "",
                }
            )
        except Exception:
            pass

        device = "gpu" if use_gpu else "cpu"
        try:
            import paddleocr

            version = str(getattr(paddleocr, "__version__", "0"))
            major = int(version.split(".", 1)[0])
        except Exception:
            major = 0

        if major >= 3:
            from paddleocr import TextRecognition

            return TextRecognition(
                model_name="en_PP-OCRv4_mobile_rec",
                device=device,
                enable_mkldnn=False,
                cpu_threads=1,
            )

        from paddleocr import PaddleOCR

        try:
            return PaddleOCR(
                use_angle_cls=False,
                lang="en",
                use_gpu=use_gpu,
                enable_mkldnn=False,
                cpu_threads=1,
                show_log=False,
            )
        except TypeError:
            return PaddleOCR(
                lang="en",
                use_textline_orientation=False,
            )

    @staticmethod
    def _prepare_image(image: np.ndarray) -> np.ndarray:
        if len(image.shape) == 2:
            return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        return image

    def recognize(self, image: np.ndarray) -> tuple[str, float | None]:
        prepared = self._prepare_image(image)

        last_type_error: TypeError | None = None
        if hasattr(self.reader, "ocr"):
            try:
                result = self.reader.ocr(prepared, det=False, cls=False)
                text, confidence = extract_text_and_confidence(result)
                if text:
                    return text, confidence
            except TypeError as exc:
                last_type_error = exc

            try:
                result = self.reader.ocr(prepared, cls=False)
                return extract_text_and_confidence(result)
            except TypeError as exc:
                last_type_error = exc

        if hasattr(self.reader, "predict"):
            result = self.reader.predict(prepared)
            return extract_text_and_confidence(result)

        if last_type_error is not None:
            raise last_type_error
        raise RuntimeError("El motor OCR no expone una API compatible")
