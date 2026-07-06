"""Small input-state helpers for assistant-live."""

from __future__ import annotations

import ctypes
import platform
from ctypes import wintypes


class InputStateError(RuntimeError):
    """Raised when keyboard or mouse state cannot be read."""


def _require_windows_user32() -> ctypes.WinDLL:
    if platform.system() != "Windows":
        raise InputStateError(
            "La lectura de ALT/raton esta implementada con la API de Windows. "
            "Ejecuta assistant-live en Windows o anade un backend de input para tu sistema."
        )
    try:
        return ctypes.WinDLL("user32", use_last_error=True)
    except OSError as exc:  # pragma: no cover - depends on OS
        raise InputStateError("No se pudo cargar user32.dll para leer teclado/raton.") from exc


def is_alt_pressed() -> bool:
    """Return True when left/right ALT is currently pressed."""

    user32 = _require_windows_user32()
    vk_menu = 0x12
    vk_lmenu = 0xA4
    vk_rmenu = 0xA5
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (vk_menu, vk_lmenu, vk_rmenu))


class _Point(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def get_mouse_position() -> tuple[int, int]:
    """Return the current mouse position in absolute desktop coordinates."""

    user32 = _require_windows_user32()
    point = _Point()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise InputStateError("No se pudo leer la posicion del raton.")
    return int(point.x), int(point.y)
