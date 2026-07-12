from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

from ..domain.models import (
    HotkeyConflictReason,
    HotkeyModifier,
    HotkeyRegistrationError,
    HotkeySpec,
)

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

_HOTKEY_ID = 1

_NAMED_VK: dict[str, int] = {
    "SPACE": 0x20,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "TAB": 0x09,
    "ESCAPE": 0x1B,
    "ESC": 0x1B,
    "BACKSPACE": 0x08,
    "DELETE": 0x2E,
    "INSERT": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
}
for _n in range(1, 25):
    _NAMED_VK[f"F{_n}"] = 0x6F + _n  # F1=0x70 ... F24=0x87


class _NativeHotkeyApi(Protocol):
    def register_hotkey(self, hotkey_id: int, modifiers: int, virtual_key: int) -> bool: ...
    def unregister_hotkey(self, hotkey_id: int) -> bool: ...
    def last_error(self) -> int: ...


class _User32HotkeyApi:
    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.RegisterHotKey.argtypes = (
            ctypes.wintypes.HWND,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
        )
        self._user32.RegisterHotKey.restype = ctypes.wintypes.BOOL
        self._user32.UnregisterHotKey.argtypes = (ctypes.wintypes.HWND, ctypes.c_int)
        self._user32.UnregisterHotKey.restype = ctypes.wintypes.BOOL

    def register_hotkey(self, hotkey_id: int, modifiers: int, virtual_key: int) -> bool:
        return bool(self._user32.RegisterHotKey(None, hotkey_id, modifiers, virtual_key))

    def unregister_hotkey(self, hotkey_id: int) -> bool:
        return bool(self._user32.UnregisterHotKey(None, hotkey_id))

    def last_error(self) -> int:
        return ctypes.get_last_error()


def hotkey_to_win32(spec: HotkeySpec) -> tuple[int, int]:
    """Convert a HotkeySpec into (modifier bitmask, virtual-key code).

    Pure and OS-independent (no ctypes/user32 calls) so it can be unit tested without
    touching Windows APIs. Raises ValueError for a key with no known VK mapping.
    """
    mods = MOD_NOREPEAT
    if HotkeyModifier.ALT in spec.modifiers:
        mods |= MOD_ALT
    if HotkeyModifier.CONTROL in spec.modifiers:
        mods |= MOD_CONTROL
    if HotkeyModifier.SHIFT in spec.modifiers:
        mods |= MOD_SHIFT
    if HotkeyModifier.WIN in spec.modifiers:
        mods |= MOD_WIN

    key = spec.key
    if len(key) == 1 and (key.isalnum()):
        return mods, ord(key.upper())
    if key in _NAMED_VK:
        return mods, _NAMED_VK[key]
    raise ValueError(f"No virtual-key mapping for hotkey key {key!r}")


def _should_fire(msg_message: int, w_param: int, expected_id: int) -> bool:
    """Pure predicate for whether a native Windows message is our hotkey trigger."""
    return msg_message == WM_HOTKEY and w_param == expected_id


class Win32HotkeyAdapter(QObject, QAbstractNativeEventFilter):
    """Registers a single global hotkey via user32 RegisterHotKey/UnregisterHotKey.

    Uses QAbstractNativeEventFilter to observe WM_HOTKEY messages posted to this
    thread's message queue (RegisterHotKey is called with hWnd=None).
    """

    triggered = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        native_api: _NativeHotkeyApi | None = None,
    ) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Win32HotkeyAdapter requires Windows")
        app = QCoreApplication.instance()
        if app is None:
            raise RuntimeError("Win32HotkeyAdapter requires a QCoreApplication instance")
        QObject.__init__(self, parent)
        QAbstractNativeEventFilter.__init__(self)
        self._native_api = native_api or _User32HotkeyApi()
        self._registered = False
        self._registered_spec: HotkeySpec | None = None
        app.installNativeEventFilter(self)

    def register(self, spec: HotkeySpec) -> None:
        try:
            mods, vk = hotkey_to_win32(spec)
        except ValueError as exc:
            raise HotkeyRegistrationError(spec, HotkeyConflictReason.INVALID_COMBINATION) from exc

        if self._registered_spec == spec:
            return

        previous_spec = self._registered_spec
        if self._registered and not self._native_api.unregister_hotkey(_HOTKEY_ID):
            raise HotkeyRegistrationError(
                spec,
                HotkeyConflictReason.UNKNOWN,
                win32_error=self._native_api.last_error(),
            )
        self._registered = False
        self._registered_spec = None

        try:
            self._register_native(spec, mods, vk)
        except HotkeyRegistrationError:
            if previous_spec is not None:
                previous_mods, previous_vk = hotkey_to_win32(previous_spec)
                self._register_native(previous_spec, previous_mods, previous_vk)
            raise

    def _register_native(self, spec: HotkeySpec, modifiers: int, virtual_key: int) -> None:
        if not self._native_api.register_hotkey(_HOTKEY_ID, modifiers, virtual_key):
            error_code = self._native_api.last_error()
            reason = (
                HotkeyConflictReason.ALREADY_REGISTERED
                if error_code == ERROR_HOTKEY_ALREADY_REGISTERED
                else HotkeyConflictReason.UNKNOWN
            )
            raise HotkeyRegistrationError(spec, reason, win32_error=error_code)
        self._registered = True
        self._registered_spec = spec

    def unregister(self) -> None:
        if not self._registered:
            return
        self._native_api.unregister_hotkey(_HOTKEY_ID)
        self._registered = False
        self._registered_spec = None

    def connect_triggered(self, slot: Callable[[], None]) -> None:
        self.triggered.connect(slot)

    def nativeEventFilter(self, eventType: object, message: int) -> tuple[bool, int]:
        msg = ctypes.wintypes.MSG.from_address(int(message))
        if _should_fire(msg.message, msg.wParam, _HOTKEY_ID):
            self.triggered.emit()
        return False, 0
