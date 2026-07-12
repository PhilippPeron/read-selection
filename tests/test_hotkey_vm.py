from __future__ import annotations

import sys
from collections.abc import Callable, Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.domain.models import (
    HotkeyConflictReason,
    HotkeyModifier,
    HotkeyRegistrationError,
    HotkeySpec,
)
from read_selection.infrastructure.settings_adapter import SettingsAdapter
from read_selection.presentation.view_models.hotkey_vm import HotkeyViewModel


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


@pytest.fixture
def settings() -> Iterator[SettingsAdapter]:
    adapter = SettingsAdapter("test_hotkey_vm")
    adapter.clear()
    yield adapter
    adapter.clear()


class _FakeHotkeyPort:
    """Deterministic HotkeyPort test double: never touches Win32."""

    def __init__(self) -> None:
        self.registered: list[HotkeySpec] = []
        self.unregister_calls = 0
        self.next_error: HotkeyRegistrationError | None = None

    def register(self, spec: HotkeySpec) -> None:
        if self.next_error is not None:
            raise self.next_error
        self.registered.append(spec)

    def unregister(self) -> None:
        self.unregister_calls += 1

    def connect_triggered(self, slot: Callable[[], None]) -> None:
        return


def test_hotkey_text_reflects_persisted_spec_by_default(settings: SettingsAdapter) -> None:
    vm = HotkeyViewModel(_FakeHotkeyPort(), settings)
    assert vm.hotkey_text == "Ctrl+Alt+Space"


def test_initial_register_registers_persisted_spec(settings: SettingsAdapter) -> None:
    hotkey = _FakeHotkeyPort()
    vm = HotkeyViewModel(hotkey, settings)

    error = vm.initial_register()

    assert error is None
    assert hotkey.registered == [HotkeySpec.default()]


def test_initial_register_reports_conflict_without_raising(settings: SettingsAdapter) -> None:
    hotkey = _FakeHotkeyPort()
    hotkey.next_error = HotkeyRegistrationError(
        HotkeySpec.default(), HotkeyConflictReason.ALREADY_REGISTERED
    )
    vm = HotkeyViewModel(hotkey, settings)

    error = vm.initial_register()

    assert error is hotkey.next_error
    assert vm.status_message_key == "settings.hotkey.conflict"


def test_apply_registers_and_persists_valid_hotkey(settings: SettingsAdapter) -> None:
    hotkey = _FakeHotkeyPort()
    vm = HotkeyViewModel(hotkey, settings)

    vm.apply("Ctrl+Shift+T")

    assert vm.hotkey_text == "Ctrl+Shift+T"
    assert vm.status_message_key == "settings.hotkey.registered"
    expected_spec = HotkeySpec(modifiers=HotkeyModifier.CONTROL | HotkeyModifier.SHIFT, key="T")
    assert hotkey.registered == [expected_spec]
    assert settings.get_hotkey_spec() == expected_spec


def test_apply_with_invalid_text_reports_invalid_without_registering(
    settings: SettingsAdapter,
) -> None:
    hotkey = _FakeHotkeyPort()
    vm = HotkeyViewModel(hotkey, settings)
    original_text = vm.hotkey_text

    vm.apply("not a hotkey")

    assert vm.status_message_key == "settings.hotkey.invalid"
    assert hotkey.registered == []
    assert vm.hotkey_text == original_text


def test_apply_with_conflicting_hotkey_does_not_persist(settings: SettingsAdapter) -> None:
    hotkey = _FakeHotkeyPort()
    vm = HotkeyViewModel(hotkey, settings)
    original_text = vm.hotkey_text
    hotkey.next_error = HotkeyRegistrationError(
        HotkeySpec.default(), HotkeyConflictReason.ALREADY_REGISTERED
    )

    vm.apply("Ctrl+Alt+X")

    assert vm.status_message_key == "settings.hotkey.conflict"
    assert vm.hotkey_text == original_text
    assert settings.get_hotkey_spec().to_text() == original_text
