from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.domain.models import HotkeyModifier, HotkeySpec, OverlayMode
from read_selection.infrastructure.settings_adapter import SettingsAdapter


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


def test_default_language() -> None:
    s = SettingsAdapter("test_settings_default")
    s.clear()
    assert s.get_language() == "en"


def test_set_and_get_language() -> None:
    s = SettingsAdapter("test_settings_lang")
    s.clear()
    s.set_language("de")
    assert s.get_language() == "de"


def test_default_overlay_mode() -> None:
    s = SettingsAdapter("test_settings_overlay")
    s.clear()
    assert s.get_overlay_mode() == OverlayMode.COMPACT


def test_set_and_get_overlay_mode() -> None:
    s = SettingsAdapter("test_settings_overlay2")
    s.clear()
    s.set_overlay_mode(OverlayMode.EXPANDED)
    assert s.get_overlay_mode() == OverlayMode.EXPANDED
    s.set_overlay_mode(OverlayMode.ICON)
    assert s.get_overlay_mode() == OverlayMode.ICON


def test_main_window_visible_default() -> None:
    s = SettingsAdapter("test_settings_vis")
    s.clear()
    assert s.get_main_window_visible() is True


def test_set_main_window_visible() -> None:
    s = SettingsAdapter("test_settings_vis2")
    s.clear()
    s.set_main_window_visible(False)
    assert s.get_main_window_visible() is False


def test_default_hotkey_spec_is_ctrl_alt_space() -> None:
    s = SettingsAdapter("test_settings_hotkey_default")
    s.clear()
    assert s.get_hotkey_spec() == HotkeySpec.default()


def test_set_and_get_hotkey_spec() -> None:
    s = SettingsAdapter("test_settings_hotkey")
    s.clear()
    spec = HotkeySpec(modifiers=HotkeyModifier.CONTROL | HotkeyModifier.SHIFT, key="T")
    s.set_hotkey_spec(spec)
    assert s.get_hotkey_spec() == spec


def test_get_hotkey_spec_falls_back_to_default_on_corrupt_value() -> None:
    s = SettingsAdapter("test_settings_hotkey_corrupt")
    s.clear()
    s._settings.setValue("hotkey_spec", "not a valid hotkey")
    assert s.get_hotkey_spec() == HotkeySpec.default()
