from __future__ import annotations

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from ..domain.models import (
    SELECTION_MAX_CHARS,
    CaptureFailureReason,
    DiagnosticEvent,
    SelectionCaptureError,
    SelectionTooLargeError,
)
from ..domain.ports import DiagnosticsPort, PlaybackSinkPort, SelectionCapturePort
from .markdown_normalizer import normalize_text, truncate_text

_REASON_TR_KEYS: dict[CaptureFailureReason, str] = {
    CaptureFailureReason.EMPTY_SELECTION: "capture.error.empty",
    CaptureFailureReason.PROTECTED_APPLICATION: "capture.error.protected",
    CaptureFailureReason.NO_FOCUSED_CONTROL: "capture.error.no_focus",
    CaptureFailureReason.CLIPBOARD_TIMEOUT: "capture.error.timeout",
    CaptureFailureReason.CLIPBOARD_UNAVAILABLE: "capture.error.clipboard_unavailable",
    CaptureFailureReason.CLIPBOARD_RESTORE_FAILED: "capture.error.clipboard_restore_failed",
    CaptureFailureReason.UNKNOWN: "capture.error.unknown",
}


class SelectionCaptureFlow(QObject):
    """Orchestrates hotkey-triggered capture: feedback, capture, normalize, playback.

    Deliberately decoupled from HotkeyPort and any view model: the composition root
    connects a HotkeyPort's trigger to trigger_capture() and reacts to this object's
    signals (feedbackRequested, captureSucceeded, captureFailed, largeSelectionPending).
    """

    feedbackRequested = Signal()
    captureSucceeded = Signal()
    captureFailed = Signal(str, str)  # reason_code, translation_key
    largeSelectionPending = Signal(int)  # character count
    errorMessageKeyChanged = Signal(str)
    largeSelectionCountChanged = Signal(int)

    def __init__(
        self,
        capture: SelectionCapturePort,
        diagnostics: DiagnosticsPort,
        playback: PlaybackSinkPort,
        max_chars: int = SELECTION_MAX_CHARS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._capture = capture
        self._diagnostics = diagnostics
        self._playback = playback
        self._max_chars = max_chars
        self._pending_raw_text = ""
        self._error_message_key = ""
        self._large_selection_count = 0
        self._capture_scheduled = False

    @property
    def error_message_key(self) -> str:
        return self._error_message_key

    @property
    def large_selection_count(self) -> int:
        return self._large_selection_count

    @Property(str, notify=errorMessageKeyChanged)
    def errorMessageKey(self) -> str:
        return self.error_message_key

    @Property(int, notify=largeSelectionCountChanged)
    def largeSelectionCount(self) -> int:
        return self.large_selection_count

    @Slot()
    def triggerCapture(self) -> None:
        if self._capture_scheduled:
            return
        self._playback.beginCapture()
        self.feedbackRequested.emit()
        self._pending_raw_text = ""
        if self._error_message_key:
            self._error_message_key = ""
            self.errorMessageKeyChanged.emit("")
        self._capture_scheduled = True
        QTimer.singleShot(0, self._capture_selection)

    @Slot()
    def _capture_selection(self) -> None:
        self._capture_scheduled = False
        try:
            capture = self._capture.capture(self._max_chars)
        except SelectionCaptureError as exc:
            self._diagnostics.record(
                DiagnosticEvent(
                    code="capture.failed",
                    message="Selection capture failed",
                    context={
                        "reason": exc.reason.value,
                        "elapsed_ms": f"{exc.elapsed_ms:.3f}",
                        "clipboard_restored": _format_optional_bool(exc.clipboard_restored),
                    },
                )
            )
            self._fail(exc.reason)
            return
        except Exception as exc:
            self._diagnostics.record(
                DiagnosticEvent(
                    code="capture.failed",
                    message="Unexpected selection capture failure",
                    context={
                        "reason": CaptureFailureReason.UNKNOWN.value,
                        "error_type": type(exc).__name__,
                    },
                )
            )
            self._fail(CaptureFailureReason.UNKNOWN)
            return

        if not capture.text.strip():
            self._diagnostics.record(
                DiagnosticEvent(
                    code="capture.failed",
                    message="Selection capture failed",
                    context={"reason": CaptureFailureReason.EMPTY_SELECTION.value},
                )
            )
            self._fail(CaptureFailureReason.EMPTY_SELECTION)
            return

        self._diagnostics.record(
            DiagnosticEvent(
                code="capture.succeeded",
                message="Selection captured",
                context={
                    "method": capture.method.value,
                    "length": str(len(capture.text)),
                    "control_type": capture.control_type,
                    "control_class": capture.control_class,
                    "elapsed_ms": f"{capture.elapsed_ms:.3f}",
                    "clipboard_restored": _format_optional_bool(capture.clipboard_restored),
                },
            )
        )
        self._process_raw_text(capture.text)

    def _process_raw_text(self, raw_text: str) -> None:
        try:
            document = normalize_text(raw_text, max_chars=self._max_chars)
        except SelectionTooLargeError:
            self._pending_raw_text = raw_text
            self._large_selection_count = len(raw_text)
            self.largeSelectionCountChanged.emit(self._large_selection_count)
            self.largeSelectionPending.emit(len(raw_text))
            return

        if not document.text.strip():
            self._fail(CaptureFailureReason.EMPTY_SELECTION)
            return

        self._playback.loadText(document.text)
        self._playback.play()
        self.captureSucceeded.emit()

    @Slot()
    def confirmTruncate(self) -> None:
        if not self._pending_raw_text:
            return
        raw_text = self._pending_raw_text
        self._pending_raw_text = ""
        self._large_selection_count = 0
        self.largeSelectionCountChanged.emit(0)
        truncated = truncate_text(raw_text, self._max_chars)
        self._diagnostics.record(
            DiagnosticEvent(
                code="capture.truncated",
                message="Large selection truncated by user request",
                context={"length": str(len(raw_text)), "truncated_length": str(len(truncated))},
            )
        )
        self._process_raw_text(truncated)

    @Slot()
    def cancelPending(self) -> None:
        if not self._pending_raw_text:
            return
        self._diagnostics.record(
            DiagnosticEvent(
                code="capture.cancelled",
                message="Large selection cancelled by user",
                context={"length": str(len(self._pending_raw_text))},
            )
        )
        self._pending_raw_text = ""
        self._large_selection_count = 0
        self.largeSelectionCountChanged.emit(0)
        self._playback.captureFailed()

    def _fail(self, reason: CaptureFailureReason) -> None:
        self._playback.captureFailed()
        self._error_message_key = _REASON_TR_KEYS[reason]
        self.errorMessageKeyChanged.emit(self._error_message_key)
        self.captureFailed.emit(reason.value, self._error_message_key)


def _format_optional_bool(value: bool | None) -> str:
    if value is None:
        return "not_applicable"
    return "true" if value else "false"
