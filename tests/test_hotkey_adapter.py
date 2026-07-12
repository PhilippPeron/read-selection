from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.domain.models import (
    HotkeyModifier,
    HotkeyRegistrationError,
    HotkeySpec,
)
from read_selection.infrastructure.hotkey_adapter import (
    ERROR_HOTKEY_ALREADY_REGISTERED,
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    MOD_SHIFT,
    MOD_WIN,
    WM_HOTKEY,
    Win32HotkeyAdapter,
    _should_fire,
    hotkey_to_win32,
)


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


class _FakeNativeApi:
    def __init__(self) -> None:
        self.active: tuple[int, int, int] | None = None
        self.failed_virtual_keys: set[int] = set()

    def register_hotkey(self, hotkey_id: int, modifiers: int, virtual_key: int) -> bool:
        if virtual_key in self.failed_virtual_keys:
            return False
        self.active = (hotkey_id, modifiers, virtual_key)
        return True

    def unregister_hotkey(self, hotkey_id: int) -> bool:
        if self.active is not None and self.active[0] == hotkey_id:
            self.active = None
        return True

    def last_error(self) -> int:
        return ERROR_HOTKEY_ALREADY_REGISTERED


def test_hotkey_to_win32_default_ctrl_alt_space() -> None:
    mods, vk = hotkey_to_win32(HotkeySpec.default())
    assert mods == MOD_NOREPEAT | MOD_CONTROL | MOD_ALT
    assert vk == 0x20  # VK_SPACE


def test_hotkey_to_win32_includes_shift_and_win_modifiers() -> None:
    spec = HotkeySpec(
        modifiers=HotkeyModifier.CONTROL | HotkeyModifier.SHIFT | HotkeyModifier.WIN,
        key="T",
    )
    mods, vk = hotkey_to_win32(spec)
    assert mods == MOD_NOREPEAT | MOD_CONTROL | MOD_SHIFT | MOD_WIN
    assert vk == ord("T")


def test_hotkey_to_win32_maps_named_keys() -> None:
    spec = HotkeySpec(modifiers=HotkeyModifier.ALT, key="F1")
    _mods, vk = hotkey_to_win32(spec)
    assert vk == 0x70  # VK_F1


def test_hotkey_to_win32_maps_alphanumeric_single_char() -> None:
    spec = HotkeySpec(modifiers=HotkeyModifier.CONTROL, key="5")
    _mods, vk = hotkey_to_win32(spec)
    assert vk == ord("5")


def test_hotkey_to_win32_raises_for_unknown_key() -> None:
    spec = HotkeySpec(modifiers=HotkeyModifier.CONTROL, key="UNKNOWNKEY")
    with pytest.raises(ValueError, match="No virtual-key mapping"):
        hotkey_to_win32(spec)


def test_should_fire_matches_hotkey_message_and_id() -> None:
    assert _should_fire(WM_HOTKEY, 1, 1) is True


def test_should_fire_rejects_other_messages() -> None:
    assert _should_fire(0x0001, 1, 1) is False


def test_should_fire_rejects_mismatched_id() -> None:
    assert _should_fire(WM_HOTKEY, 2, 1) is False


def test_failed_reregistration_restores_previous_hotkey() -> None:
    native = _FakeNativeApi()
    adapter = Win32HotkeyAdapter(native_api=native)
    original = HotkeySpec.default()
    replacement = HotkeySpec(HotkeyModifier.CONTROL | HotkeyModifier.ALT, "F1")
    adapter.register(original)
    native.failed_virtual_keys.add(0x70)

    with pytest.raises(HotkeyRegistrationError):
        adapter.register(replacement)

    assert native.active is not None
    assert native.active[2] == 0x20
    adapter.unregister()


def test_invalid_new_key_does_not_unregister_previous_hotkey() -> None:
    native = _FakeNativeApi()
    adapter = Win32HotkeyAdapter(native_api=native)
    adapter.register(HotkeySpec.default())

    with pytest.raises(HotkeyRegistrationError):
        adapter.register(HotkeySpec(HotkeyModifier.CONTROL, ";"))

    assert native.active is not None
    assert native.active[2] == 0x20
    adapter.unregister()
