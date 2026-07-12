from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.infrastructure.settings_adapter import SettingsAdapter
from read_selection.presentation.view_models.overlay_vm import OverlayViewModel


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


@pytest.fixture
def settings() -> Iterator[SettingsAdapter]:
    adapter = SettingsAdapter("test_overlay_vm")
    adapter.clear()
    yield adapter
    adapter.clear()


def test_main_window_visibility_is_loaded_and_persisted(
    settings: SettingsAdapter,
) -> None:
    settings.set_main_window_visible(False)
    vm = OverlayViewModel(settings)

    assert vm.main_window_visible is False

    vm.setMainWindowVisible(True)

    assert vm.main_window_visible is True
    assert settings.get_main_window_visible() is True


def test_selecting_a_display_mode_restores_hidden_overlay(
    settings: SettingsAdapter,
) -> None:
    vm = OverlayViewModel(settings)
    vm.setOverlayVisible(False)

    vm.setDisplayMode("expanded")

    assert vm.overlay_visible is True
    assert vm.display_mode == "expanded"
