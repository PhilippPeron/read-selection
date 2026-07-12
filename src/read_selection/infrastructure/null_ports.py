from __future__ import annotations

from collections.abc import Callable

from ..domain.models import (
    CaptureFailureReason,
    HotkeySpec,
    SelectionCapture,
    SelectionCaptureError,
)


class NullHotkeyPort:
    """Deterministic HotkeyPort stand-in: never touches Win32, never fires.

    Used by the offscreen smoke test and on non-Windows platforms, where a real
    global hotkey cannot (or must not) be registered.
    """

    def register(self, spec: HotkeySpec) -> None:
        return

    def unregister(self) -> None:
        return

    def connect_triggered(self, slot: Callable[[], None]) -> None:
        return


class NullSelectionCapturePort:
    """Deterministic SelectionCapturePort stand-in that always reports no selection.

    Used by the offscreen smoke test and on non-Windows platforms, where no
    real UIA/clipboard capture is available.
    """

    def capture(self, max_chars: int) -> SelectionCapture:
        raise SelectionCaptureError(
            CaptureFailureReason.NO_FOCUSED_CONTROL,
            "Selection capture is not available on this platform.",
        )
