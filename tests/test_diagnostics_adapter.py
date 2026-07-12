from __future__ import annotations

import logging

from read_selection.domain.models import DiagnosticEvent
from read_selection.infrastructure.diagnostics_adapter import LoggingDiagnosticsAdapter


class _CapturingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record.getMessage())


def _make_logger() -> tuple[logging.Logger, _CapturingHandler]:
    logger = logging.getLogger("test_diagnostics_adapter")
    logger.setLevel(logging.INFO)
    handler = _CapturingHandler()
    logger.addHandler(handler)
    logger.propagate = False
    return logger, handler


def test_record_logs_allowlisted_context_values() -> None:
    logger, handler = _make_logger()
    adapter = LoggingDiagnosticsAdapter(logger)

    adapter.record(
        DiagnosticEvent(
            code="capture.succeeded",
            message="Selection captured",
            context={"method": "uia", "length": "42"},
        )
    )

    assert len(handler.records) == 1
    assert "capture.succeeded" in handler.records[0]
    assert "'method': 'uia'" in handler.records[0]
    assert "'length': '42'" in handler.records[0]

    logger.removeHandler(handler)


def test_record_redacts_non_allowlisted_context_keys() -> None:
    logger, handler = _make_logger()
    adapter = LoggingDiagnosticsAdapter(logger)

    adapter.record(
        DiagnosticEvent(
            code="capture.succeeded",
            message="Selection captured",
            context={"selected_text": "super secret user content"},
        )
    )

    message = handler.records[0]
    assert "super secret user content" not in message
    assert "<redacted-key>" in message

    logger.removeHandler(handler)


def test_record_does_not_log_free_form_message_content() -> None:
    logger, handler = _make_logger()
    adapter = LoggingDiagnosticsAdapter(logger)

    adapter.record(
        DiagnosticEvent(
            code="capture.failed",
            message="selected text must never reach logs",
        )
    )

    assert "selected text must never reach logs" not in handler.records[0]
    logger.removeHandler(handler)


def test_record_truncates_overly_long_allowlisted_values() -> None:
    logger, handler = _make_logger()
    adapter = LoggingDiagnosticsAdapter(logger)

    long_value = "x" * 500
    adapter.record(
        DiagnosticEvent(
            code="capture.succeeded",
            message="Selection captured",
            context={"control_type": long_value},
        )
    )

    message = handler.records[0]
    assert long_value not in message
    assert "\u2026" in message

    logger.removeHandler(handler)


def test_default_logger_is_scoped_to_diagnostics_namespace() -> None:
    adapter = LoggingDiagnosticsAdapter()
    assert adapter._logger.name == "read_selection.diagnostics"
