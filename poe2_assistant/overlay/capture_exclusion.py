"""Windows capture-exclusion helpers for transparent overlays."""

from __future__ import annotations

import ctypes
import logging
import platform
from typing import Any


LOGGER = logging.getLogger(__name__)

WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011


def set_excluded_from_capture(widget: Any, enabled: bool) -> bool:
    """Ask Windows not to include ``widget`` in screen captures."""

    if platform.system().lower() != "windows":
        LOGGER.info("capture_exclusion_skipped platform=%s", platform.system())
        return False

    try:
        hwnd = int(widget.winId())
    except Exception:
        LOGGER.exception("capture_exclusion_failed reason=invalid_hwnd")
        return False

    affinity = WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
    try:
        result = bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, affinity))
    except Exception:
        LOGGER.exception("capture_exclusion_failed hwnd=%s", hwnd)
        return False

    if result:
        event_name = "capture_exclusion_enabled" if enabled else "capture_exclusion_disabled"
        LOGGER.info("%s hwnd=%s", event_name, hwnd)
    else:
        LOGGER.warning("capture_exclusion_failed hwnd=%s error=%s", hwnd, _last_error())
    return result


def _last_error() -> int:
    try:
        return int(ctypes.get_last_error() or ctypes.windll.kernel32.GetLastError())
    except Exception:
        return 0
