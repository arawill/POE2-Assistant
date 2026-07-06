"""Normalization helpers for item tooltip OCR text."""

from __future__ import annotations

import re


def normalize_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def normalize_ocr_text(text: str) -> str:
    normalized = normalize_spaces(text)
    replacements = {
        "％": "%",
        "＋": "+",
        "–": "-",
        "—": "-",
        "ltem": "Item",
        "Arm0ur": "Armour",
        "Enerqy": "Energy",
        "Reslstance": "Resistance",
        "reslstance": "Resistance",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    normalized = re.sub(r"\s+%", "%", normalized)
    normalized = re.sub(r"([+-])\s+(\d)", r"\1\2", normalized)
    normalized = re.sub(r"(\d)\s+%", r"\1%", normalized)
    return normalized.strip(" -")


def canonicalize_name(text: str | None) -> str | None:
    if not text:
        return None
    return normalize_ocr_text(text).title()


def canonicalize_mod_text(text: str) -> str:
    text = normalize_ocr_text(text)
    text = re.sub(r"\bresistances\b", "Resistance", text, flags=re.IGNORECASE)
    text = re.sub(r"\benergy shield\b", "Energy Shield", text, flags=re.IGNORECASE)
    text = re.sub(r"\barmour\b", "Armour", text, flags=re.IGNORECASE)
    text = re.sub(r"\bevasion rating\b", "Evasion Rating", text, flags=re.IGNORECASE)
    text = re.sub(r"\bfire resistance\b", "Fire Resistance", text, flags=re.IGNORECASE)
    text = re.sub(r"\bcold resistance\b", "Cold Resistance", text, flags=re.IGNORECASE)
    text = re.sub(r"\blightning resistance\b", "Lightning Resistance", text, flags=re.IGNORECASE)
    return text


def extract_numbers(text: str) -> list[int | float]:
    values: list[int | float] = []
    for raw in re.findall(r"[+-]?\d+(?:\.\d+)?", text):
        value = float(raw) if "." in raw else int(raw)
        values.append(value)
    return values
