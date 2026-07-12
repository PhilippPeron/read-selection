from __future__ import annotations

import logging

from ..domain.models import DiagnosticEvent

_ALLOWED_CONTEXT_KEYS = frozenset(
    {
        "method",
        "control_type",
        "control_class",
        "reason",
        "length",
        "truncated_length",
        "elapsed_ms",
        "clipboard_restored",
        "error_type",
        "hotkey",
        "win32_error",
        "action",
    }
)
_MAX_VALUE_LENGTH = 200
_REDACTED_PLACEHOLDER = "<redacted-key>"


class LoggingDiagnosticsAdapter:
    """Logs DiagnosticEvent values via the standard logging module, with redaction.

    Only an allow-listed set of context keys is ever logged; any other key's value
    is replaced with a placeholder so raw selected text or credentials can never
    reach the log, even if a caller passes them by mistake.
    """

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._logger = logger or logging.getLogger("read_selection.diagnostics")

    def record(self, event: DiagnosticEvent) -> None:
        safe_context = {key: self._redact_value(key, value) for key, value in event.context.items()}
        self._logger.info("%s %s", event.code, safe_context)

    @staticmethod
    def _redact_value(key: str, value: str) -> str:
        if key not in _ALLOWED_CONTEXT_KEYS:
            return _REDACTED_PLACEHOLDER
        if len(value) > _MAX_VALUE_LENGTH:
            return value[:_MAX_VALUE_LENGTH] + "\u2026"
        return value
