from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.presentation.tokens import ThemeViewModel, load_tokens


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


def test_load_tokens_returns_dict() -> None:
    tokens = load_tokens()
    assert isinstance(tokens, dict)
    assert "radius" in tokens
    assert "spacing" in tokens
    assert "size" in tokens


def test_theme_vm_radius_matches_tokens() -> None:
    tokens = load_tokens()
    vm = ThemeViewModel(tokens)
    assert vm.radius_foreground == tokens["radius"]["foreground"]
    assert vm.radius_icon == tokens["radius"]["icon"]
    assert vm.radius_control == tokens["radius"]["control"]


def test_theme_vm_geometry_spec() -> None:
    tokens = load_tokens()
    vm = ThemeViewModel(tokens)
    assert vm.size_expanded_width == tokens["size"]["expandedWidthDefault"] == 460
    assert vm.size_expanded_height == tokens["size"]["expandedHeightDefault"] == 320
    assert vm.size_compact_width == tokens["size"]["compactWidthDefault"] == 392
    assert vm.size_compact_height == 64
    assert vm.size_icon == 52
    assert vm.size_pointer_target == 40


def test_theme_vm_motion_tokens() -> None:
    tokens = load_tokens()
    vm = ThemeViewModel(tokens)
    assert vm.motion_transition == 180
    assert vm.motion_feedback == 120
    assert vm.reduced_motion is False


def test_theme_vm_reduced_motion_override() -> None:
    tokens = load_tokens()
    vm = ThemeViewModel(tokens, reduced_motion=True)
    assert vm.reduced_motion is True


def test_theme_vm_dark_colors_present() -> None:
    tokens = load_tokens()
    vm = ThemeViewModel(tokens)
    assert vm.color_overlay_dark.startswith("#")
    assert vm.color_accent_dark.startswith("#")
    assert vm.color_text_primary_dark.startswith("#")


def test_theme_vm_warning_colors_present() -> None:
    tokens = load_tokens()
    vm = ThemeViewModel(tokens)
    assert vm.color_warning_light == tokens["light"]["warning"]
    assert vm.color_warning_dark == tokens["dark"]["warning"]
    assert vm.color_warning_light.startswith("#")
    assert vm.color_warning_dark.startswith("#")
