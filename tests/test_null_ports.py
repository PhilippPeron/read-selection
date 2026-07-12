from __future__ import annotations

import pytest

from read_selection.domain.models import CaptureFailureReason, HotkeySpec, SelectionCaptureError
from read_selection.infrastructure.null_ports import NullHotkeyPort, NullSelectionCapturePort


def test_null_hotkey_port_register_is_a_no_op() -> None:
    port = NullHotkeyPort()
    port.register(HotkeySpec.default())  # must not raise
    port.unregister()  # must not raise


def test_null_hotkey_port_connect_triggered_never_calls_slot() -> None:
    port = NullHotkeyPort()
    calls: list[None] = []
    port.connect_triggered(lambda: calls.append(None))
    assert calls == []


def test_null_selection_capture_port_always_raises_no_focused_control() -> None:
    port = NullSelectionCapturePort()
    with pytest.raises(SelectionCaptureError) as exc_info:
        port.capture(100_000)
    assert exc_info.value.reason is CaptureFailureReason.NO_FOCUSED_CONTROL
