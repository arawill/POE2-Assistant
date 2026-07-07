"""Windows global hotkeys for the Clanker overlay."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import platform
import threading
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QObject, Signal


LOGGER = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012


_VK_BY_NAME = {
    "space": 0x20,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}

_MOD_BY_NAME = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "meta": MOD_WIN,
}


@dataclass(frozen=True)
class ParsedHotkey:
    text: str
    modifiers: int
    vk: int


def parse_hotkey(value: str) -> ParsedHotkey:
    """Parse a compact hotkey string such as ``shift+space`` or ``f8``."""

    parts = [part.strip().lower() for part in value.replace(" ", "").split("+") if part.strip()]
    if not parts:
        raise ValueError("Hotkey vacio")

    modifiers = MOD_NOREPEAT
    key_name = parts[-1]
    for part in parts[:-1]:
        modifier = _MOD_BY_NAME.get(part)
        if modifier is None:
            raise ValueError(f"Modificador de hotkey no soportado: {part}")
        modifiers |= modifier

    vk = _VK_BY_NAME.get(key_name)
    if vk is None:
        if len(key_name) == 1:
            vk = ord(key_name.upper())
        else:
            raise ValueError(f"Tecla de hotkey no soportada: {key_name}")

    return ParsedHotkey(text="+".join(parts), modifiers=modifiers, vk=vk)


class GlobalHotkeyManager(QObject):
    """Register Windows hotkeys and emit Qt signals from the main thread."""

    activated = Signal(str)
    registration_failed = Signal(str, str)

    def __init__(
        self,
        hotkeys: dict[str, str],
        *,
        enabled: bool | None = None,
        registrar: Callable[[int, int, int], bool] | None = None,
        unregistrar: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__()
        self.hotkeys = dict(hotkeys)
        self.enabled = platform.system().lower() == "windows" if enabled is None else enabled
        self._registrar = registrar
        self._unregistrar = unregistrar
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._running = threading.Event()
        self._registered: dict[int, str] = {}
        self.errors: dict[str, str] = {}

    @property
    def registered_actions(self) -> set[str]:
        return set(self._registered.values())

    def start(self) -> None:
        if not self.enabled:
            LOGGER.info("global_hotkeys_disabled")
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._run, name="clanker-hotkeys", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._thread_id is not None and platform.system().lower() == "windows":
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                LOGGER.exception("global_hotkeys_stop_failed")
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._thread = None

    def _run(self) -> None:
        try:
            self._register_all()
            if self._registrar is not None:
                while self._running.is_set():
                    self._running.wait(0.05)
                return
            self._message_loop()
        finally:
            self._unregister_all()

    def _register_all(self) -> None:
        seen: set[tuple[int, int]] = set()
        self._thread_id = _current_thread_id()
        for index, (action, text) in enumerate(self.hotkeys.items(), start=1):
            try:
                parsed = parse_hotkey(text)
            except ValueError as exc:
                self.errors[action] = str(exc)
                self.registration_failed.emit(action, str(exc))
                LOGGER.warning("global_hotkey_parse_failed action=%s error=%s", action, exc)
                continue

            combo = (parsed.modifiers, parsed.vk)
            if combo in seen:
                message = f"Hotkey duplicado: {text}"
                self.errors[action] = message
                self.registration_failed.emit(action, message)
                LOGGER.warning("global_hotkey_duplicate action=%s hotkey=%s", action, text)
                continue
            seen.add(combo)

            hotkey_id = index
            if self._register_hotkey(hotkey_id, parsed.modifiers, parsed.vk):
                self._registered[hotkey_id] = action
                LOGGER.info("global_hotkey_registered action=%s hotkey=%s", action, parsed.text)
            else:
                error_code = _last_error()
                message = f"No se pudo registrar {text} (WinError {error_code})"
                self.errors[action] = message
                self.registration_failed.emit(action, message)
                LOGGER.warning("global_hotkey_register_failed action=%s error=%s", action, message)

    def _message_loop(self) -> None:
        user32 = ctypes.windll.user32
        msg = ctypes.wintypes.MSG()
        while self._running.is_set():
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result == 0:
                break
            if result == -1:
                LOGGER.warning("global_hotkey_get_message_failed error=%s", _last_error())
                break
            if msg.message == WM_HOTKEY:
                action = self._registered.get(int(msg.wParam))
                if action:
                    self.activated.emit(action)

    def _register_hotkey(self, hotkey_id: int, modifiers: int, vk: int) -> bool:
        if self._registrar is not None:
            return bool(self._registrar(hotkey_id, modifiers, vk))
        return bool(ctypes.windll.user32.RegisterHotKey(None, hotkey_id, modifiers, vk))

    def _unregister_all(self) -> None:
        registered = list(self._registered)
        for hotkey_id in registered:
            try:
                if self._unregistrar is not None:
                    self._unregistrar(hotkey_id)
                else:
                    ctypes.windll.user32.UnregisterHotKey(None, hotkey_id)
            except Exception:
                LOGGER.exception("global_hotkey_unregister_failed id=%s", hotkey_id)
        self._registered.clear()
        LOGGER.info("global_hotkeys_released")


def _current_thread_id() -> int:
    if platform.system().lower() != "windows":
        return threading.get_ident()
    return int(ctypes.windll.kernel32.GetCurrentThreadId())


def _last_error() -> int:
    if platform.system().lower() != "windows":
        return 0
    return int(ctypes.get_last_error() or ctypes.windll.kernel32.GetLastError())
