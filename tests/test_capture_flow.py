from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.application.capture_flow import SelectionCaptureFlow
from read_selection.domain.models import (
    CaptureFailureReason,
    CaptureMethod,
    DiagnosticEvent,
    SelectionCapture,
    SelectionCaptureError,
)


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


class _FakeCapturePort:
    """Deterministic SelectionCapturePort test double: returns/raises on demand."""

    def __init__(self) -> None:
        self.next_result: SelectionCapture | None = None
        self.next_error: SelectionCaptureError | None = None
        self.next_unexpected_error: Exception | None = None
        self.calls: list[int] = []

    def capture(self, max_chars: int) -> SelectionCapture:
        self.calls.append(max_chars)
        if self.next_unexpected_error is not None:
            raise self.next_unexpected_error
        if self.next_error is not None:
            raise self.next_error
        assert self.next_result is not None
        return self.next_result


class _FakeDiagnostics:
    def __init__(self) -> None:
        self.events: list[DiagnosticEvent] = []

    def record(self, event: DiagnosticEvent) -> None:
        self.events.append(event)


class _FakePlayback:
    def __init__(self) -> None:
        self.loaded_texts: list[str] = []
        self.play_calls = 0
        self.begin_capture_calls = 0
        self.capture_failed_calls = 0

    def beginCapture(self) -> None:
        self.begin_capture_calls += 1

    def captureFailed(self) -> None:
        self.capture_failed_calls += 1

    def loadText(self, text: str) -> None:
        self.loaded_texts.append(text)

    def play(self) -> None:
        self.play_calls += 1


@pytest.fixture
def parts() -> tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback]:
    capture = _FakeCapturePort()
    diagnostics = _FakeDiagnostics()
    playback = _FakePlayback()
    flow = SelectionCaptureFlow(capture, diagnostics, playback, max_chars=100_000)
    return flow, capture, diagnostics, playback


def _run_scheduled_capture(flow: SelectionCaptureFlow) -> None:
    flow.triggerCapture()
    app = QCoreApplication.instance()
    assert app is not None
    app.processEvents()


def test_trigger_capture_emits_feedback_immediately(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, _diagnostics, _playback = parts
    capture.next_result = SelectionCapture(method=CaptureMethod.UIA, text="Hello world.")
    feedback_events: list[None] = []
    flow.feedbackRequested.connect(lambda: feedback_events.append(None))

    flow.triggerCapture()

    assert len(feedback_events) == 1
    assert _playback.begin_capture_calls == 1
    assert capture.calls == []


def test_successful_capture_replaces_playback(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, diagnostics, playback = parts
    capture.next_result = SelectionCapture(method=CaptureMethod.UIA, text="Hello world.")
    succeeded: list[None] = []
    flow.captureSucceeded.connect(lambda: succeeded.append(None))

    _run_scheduled_capture(flow)

    assert playback.loaded_texts == ["Hello world."]
    assert playback.play_calls == 1
    assert len(succeeded) == 1
    assert any(event.code == "capture.succeeded" for event in diagnostics.events)


def test_capture_error_surfaces_translation_key_and_clears_on_retry(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, diagnostics, playback = parts
    capture.next_error = SelectionCaptureError(
        CaptureFailureReason.PROTECTED_APPLICATION, "protected field"
    )
    failures: list[tuple[str, str]] = []
    flow.captureFailed.connect(lambda reason, key: failures.append((reason, key)))

    _run_scheduled_capture(flow)

    assert flow.error_message_key == "capture.error.protected"
    assert failures == [("protected_application", "capture.error.protected")]
    assert playback.loaded_texts == []
    assert any(event.code == "capture.failed" for event in diagnostics.events)

    # A subsequent successful trigger clears the stale error state.
    capture.next_error = None
    capture.next_result = SelectionCapture(method=CaptureMethod.UIA, text="Recovered text.")
    _run_scheduled_capture(flow)

    assert flow.error_message_key == ""
    assert playback.loaded_texts == ["Recovered text."]


def test_empty_selection_reports_empty_error(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, _diagnostics, playback = parts
    capture.next_result = SelectionCapture(method=CaptureMethod.CLIPBOARD, text="   ")

    _run_scheduled_capture(flow)

    assert flow.error_message_key == "capture.error.empty"
    assert playback.loaded_texts == []
    assert playback.capture_failed_calls == 1


def test_large_selection_pending_offers_truncate_or_cancel(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, _diagnostics, playback = parts
    big_text = "word " * 30_000  # well over the 100k-char cap used by the fixture's flow
    capture.next_result = SelectionCapture(method=CaptureMethod.CLIPBOARD, text=big_text)
    pending: list[int] = []
    flow.largeSelectionPending.connect(pending.append)

    _run_scheduled_capture(flow)

    assert pending == [len(big_text)]
    assert flow.large_selection_count == len(big_text)
    assert playback.loaded_texts == []


def test_confirm_truncate_normalizes_and_plays_truncated_text(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, diagnostics, playback = parts
    big_text = "word " * 30_000
    capture.next_result = SelectionCapture(method=CaptureMethod.CLIPBOARD, text=big_text)
    _run_scheduled_capture(flow)

    flow.confirmTruncate()

    assert flow.large_selection_count == 0
    assert playback.play_calls == 1
    assert playback.loaded_texts[0] != big_text
    assert len(playback.loaded_texts[0]) <= len(big_text)
    assert any(event.code == "capture.truncated" for event in diagnostics.events)


def test_cancel_pending_discards_large_selection_without_playing(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, diagnostics, playback = parts
    big_text = "word " * 30_000
    capture.next_result = SelectionCapture(method=CaptureMethod.CLIPBOARD, text=big_text)
    _run_scheduled_capture(flow)

    flow.cancelPending()

    assert flow.large_selection_count == 0
    assert playback.loaded_texts == []
    assert playback.capture_failed_calls == 1
    assert any(event.code == "capture.cancelled" for event in diagnostics.events)

    # Cancelling again with nothing pending is a safe no-op.
    flow.cancelPending()
    assert flow.large_selection_count == 0


def test_confirm_truncate_with_nothing_pending_is_a_no_op(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, _capture, _diagnostics, playback = parts

    flow.confirmTruncate()

    assert playback.loaded_texts == []
    assert playback.play_calls == 0


def test_unexpected_capture_error_is_surfaced_without_selected_text(
    parts: tuple[SelectionCaptureFlow, _FakeCapturePort, _FakeDiagnostics, _FakePlayback],
) -> None:
    flow, capture, diagnostics, playback = parts

    capture.next_unexpected_error = RuntimeError("internal failure")

    _run_scheduled_capture(flow)

    assert flow.error_message_key == "capture.error.unknown"
    assert playback.capture_failed_calls == 1
    assert diagnostics.events[-1].context["error_type"] == "RuntimeError"
