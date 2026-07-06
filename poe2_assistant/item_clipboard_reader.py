"""Read Path of Exile 2 item text from the clipboard."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


ITEM_NOT_FOUND_MESSAGE = (
    "No se detecto item en el portapapeles. Haz hover sobre un item en POE2 "
    "y pulsa Ctrl+C."
)


@dataclass(frozen=True)
class ClipboardItemText:
    raw_text: str
    lines: list[str]
    copied_at: str
    valid: bool
    reason: str | None
    copy_method: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _split_lines(raw_text: str) -> list[str]:
    return [line.strip() for line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]


def validate_clipboard_item_text(raw_text: str) -> tuple[bool, str | None]:
    lines = [line for line in _split_lines(raw_text) if line]
    lowered = "\n".join(lines).lower()

    if not raw_text.strip():
        return False, ITEM_NOT_FOUND_MESSAGE
    if "item class:" not in lowered:
        return False, ITEM_NOT_FOUND_MESSAGE
    if "rarity:" not in lowered:
        return False, ITEM_NOT_FOUND_MESSAGE

    signals = 0
    if any(line == "--------" for line in lines):
        signals += 1
    if "item level:" in lowered:
        signals += 1
    if "requires:" in lowered:
        signals += 1
    if "modifier" in lowered or "(tier:" in lowered:
        signals += 1
    if "quality:" in lowered or "sockets:" in lowered:
        signals += 1

    if signals == 0:
        return False, ITEM_NOT_FOUND_MESSAGE
    return True, None


def read_current_clipboard(copy_method: str = "manual_clipboard") -> ClipboardItemText:
    pyperclip = _load_pyperclip()
    raw_text = str(pyperclip.paste() or "")
    valid, reason = validate_clipboard_item_text(raw_text)
    return ClipboardItemText(
        raw_text=raw_text,
        lines=_split_lines(raw_text),
        copied_at=_now_iso(),
        valid=valid,
        reason=reason,
        copy_method=copy_method,
    )


def copy_hovered_item(
    delay: float = 3.0,
    restore_clipboard: bool = False,
    copy_timeout: float = 1.0,
) -> ClipboardItemText:
    """Copy the currently hovered item by sending Ctrl+C to the active window."""

    pyperclip = _load_pyperclip()
    pyautogui = _load_pyautogui()

    previous_clipboard = str(pyperclip.paste() or "")
    marker = f"POE2_ASSISTANT_CLIPBOARD_MARKER_{uuid.uuid4()}"
    pyperclip.copy(marker)

    if delay > 0:
        time.sleep(delay)

    pyautogui.hotkey("ctrl", "c")

    deadline = time.perf_counter() + max(0.1, copy_timeout)
    raw_text = ""
    while time.perf_counter() < deadline:
        raw_text = str(pyperclip.paste() or "")
        if raw_text != marker:
            break
        time.sleep(0.05)

    if raw_text == marker:
        raw_text = ""

    valid, reason = validate_clipboard_item_text(raw_text)
    if restore_clipboard:
        pyperclip.copy(previous_clipboard)

    return ClipboardItemText(
        raw_text=raw_text,
        lines=_split_lines(raw_text),
        copied_at=_now_iso(),
        valid=valid,
        reason=reason,
        copy_method="auto_ctrl_c",
    )


def require_valid_clipboard_item(item_text: ClipboardItemText) -> ClipboardItemText:
    if not item_text.valid:
        raise ValueError(item_text.reason or ITEM_NOT_FOUND_MESSAGE)
    return item_text


def _load_pyperclip():
    try:
        import pyperclip
    except ImportError as exc:
        raise RuntimeError(
            "Falta la dependencia pyperclip. Ejecuta: python -m pip install -r requirements.txt"
        ) from exc
    return pyperclip


def _load_pyautogui():
    try:
        import pyautogui
    except ImportError as exc:
        raise RuntimeError(
            "Falta la dependencia pyautogui. Ejecuta: python -m pip install -r requirements.txt"
        ) from exc
    return pyautogui
