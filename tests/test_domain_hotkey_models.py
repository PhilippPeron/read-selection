from __future__ import annotations

import pytest

from read_selection.domain.models import (
    CaptureFailureReason,
    CaptureMethod,
    DiagnosticEvent,
    HotkeyConflictReason,
    HotkeyModifier,
    HotkeyRegistrationError,
    HotkeySpec,
    NormalizedDocument,
    SelectionCapture,
    SelectionCaptureError,
    SelectionTooLargeError,
    SourceSpan,
)


def test_hotkey_spec_default_is_ctrl_alt_space() -> None:
    spec = HotkeySpec.default()
    assert spec.modifiers == HotkeyModifier.CONTROL | HotkeyModifier.ALT
    assert spec.key == "SPACE"
    assert spec.to_text() == "Ctrl+Alt+Space"


def test_hotkey_spec_normalizes_key_case_and_strips() -> None:
    spec = HotkeySpec(modifiers=HotkeyModifier.CONTROL, key="  a  ")
    assert spec.key == "A"


def test_hotkey_spec_requires_non_empty_key() -> None:
    with pytest.raises(ValueError, match="key must not be empty"):
        HotkeySpec(modifiers=HotkeyModifier.CONTROL, key="   ")


def test_hotkey_spec_requires_at_least_one_modifier() -> None:
    with pytest.raises(ValueError, match="at least one modifier"):
        HotkeySpec(modifiers=HotkeyModifier.NONE, key="A")


@pytest.mark.parametrize(
    ("text", "expected_mods", "expected_key"),
    [
        ("Ctrl+Alt+Space", HotkeyModifier.CONTROL | HotkeyModifier.ALT, "SPACE"),
        ("ctrl+shift+t", HotkeyModifier.CONTROL | HotkeyModifier.SHIFT, "T"),
        ("Win+F1", HotkeyModifier.WIN, "F1"),
        ("meta+windows+alt+q", HotkeyModifier.WIN | HotkeyModifier.ALT, "Q"),
    ],
)
def test_hotkey_spec_parse_valid_combinations(
    text: str, expected_mods: HotkeyModifier, expected_key: str
) -> None:
    spec = HotkeySpec.parse(text)
    assert spec.modifiers == expected_mods
    assert spec.key == expected_key


@pytest.mark.parametrize(
    "text",
    ["", "   ", "ctrl+", "ctrl+alt+a+b", "+"],
)
def test_hotkey_spec_parse_rejects_invalid_text(text: str) -> None:
    with pytest.raises(ValueError):
        HotkeySpec.parse(text)


def test_hotkey_spec_parse_requires_a_modifier() -> None:
    with pytest.raises(ValueError):
        HotkeySpec.parse("Space")


def test_hotkey_spec_round_trips_through_text() -> None:
    spec = HotkeySpec.default()
    assert HotkeySpec.parse(spec.to_text()) == spec


def test_hotkey_registration_error_carries_spec_and_reason() -> None:
    spec = HotkeySpec.default()
    error = HotkeyRegistrationError(spec, HotkeyConflictReason.ALREADY_REGISTERED, win32_error=1409)
    assert error.spec == spec
    assert error.reason is HotkeyConflictReason.ALREADY_REGISTERED
    assert error.win32_error == 1409
    assert "already_registered" in str(error)


def test_selection_capture_error_carries_reason() -> None:
    error = SelectionCaptureError(CaptureFailureReason.PROTECTED_APPLICATION, "nope")
    assert error.reason is CaptureFailureReason.PROTECTED_APPLICATION
    assert str(error) == "nope"


def test_selection_too_large_error_carries_lengths() -> None:
    error = SelectionTooLargeError(actual_length=150_000, max_chars=100_000)
    assert error.actual_length == 150_000
    assert error.max_chars == 100_000
    assert "150000" in str(error)


def test_selection_capture_model_defaults() -> None:
    capture = SelectionCapture(method=CaptureMethod.UIA, text="hello")
    assert capture.control_type == ""
    assert capture.control_class == ""


def test_source_span_and_normalized_document_map_to_source() -> None:
    spans = (
        SourceSpan(normalized_start=0, normalized_end=5, source_start=0, source_end=5),
        SourceSpan(normalized_start=5, normalized_end=10, source_start=20, source_end=25),
    )
    doc = NormalizedDocument(text="abcdefghij", raw_text="raw", is_markdown=False, spans=spans)
    assert doc.map_to_source(0) == 0
    assert doc.map_to_source(4) == 4
    assert doc.map_to_source(5) == 20
    assert doc.map_to_source(9) == 24
    assert doc.map_to_source(10) is None


def test_diagnostic_event_context_defaults_to_empty_dict() -> None:
    event = DiagnosticEvent(code="c", message="m")
    assert event.context == {}
