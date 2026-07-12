from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.presentation.translator import Translator
from read_selection.presentation.view_models.translator_vm import TranslatorViewModel


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


def test_tr_count_returns_generic_threshold_message_english() -> None:
    translator = Translator("en")
    assert translator.tr_count("capture.large.message", 5) == (
        "This selection is longer than 100,000 characters."
    )


def test_tr_count_returns_generic_threshold_message_german() -> None:
    translator = Translator("de")
    assert translator.tr_count("capture.large.message", 5) == (
        "Diese Auswahl ist l\u00e4nger als 100.000 Zeichen."
    )


def test_tr_count_falls_back_to_english_for_unknown_language() -> None:
    translator = Translator("fr")
    assert translator.language == "en"


def test_hotkey_and_capture_translation_keys_exist_in_both_languages() -> None:
    keys = [
        "settings.hotkey",
        "settings.hotkey.apply",
        "settings.hotkey.registered",
        "settings.hotkey.conflict",
        "settings.hotkey.invalid",
        "settings.hotkey.error",
        "capture.error.empty",
        "capture.error.protected",
        "capture.error.no_focus",
        "capture.error.timeout",
        "capture.error.clipboard_unavailable",
        "capture.error.clipboard_restore_failed",
        "capture.error.unknown",
        "capture.large.message",
        "capture.large.truncate",
        "capture.large.cancel",
    ]
    for lang in ("en", "de"):
        translator = Translator(lang)
        for key in keys:
            assert translator.tr(key) != key, f"missing translation for {key!r} in {lang!r}"


def test_provider_initialization_and_voice_dialog_keys_exist_in_both_languages() -> None:
    for lang in ("en", "de"):
        translator = Translator(lang)
        for key in ("provider.state.initializing", "provider.choose_voice"):
            assert translator.tr(key) != key, f"missing translation for {key!r} in {lang!r}"


def test_translator_view_model_translate_count_slot_without_placeholder() -> None:
    vm = TranslatorViewModel(Translator("en"))
    assert vm.translateCount("capture.large.message", 3) == (
        "This selection is longer than 100,000 characters."
    )
