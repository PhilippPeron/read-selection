from __future__ import annotations

import ctypes
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass

import comtypes
import uiautomation as automation
from PySide6.QtCore import QByteArray, QMimeData
from PySide6.QtGui import QClipboard, QGuiApplication

from ..domain.models import (
    SELECTION_MAX_CHARS,
    CaptureFailureReason,
    CaptureMethod,
    SelectionCapture,
    SelectionCaptureError,
)

CLIPBOARD_TIMEOUT_SECONDS = 1.5
_MAX_ANCESTORS = 8

ULONG_PTR = ctypes.c_size_t
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
VK_CONTROL = 0x11
VK_C = 0x43


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("virtual_key", ctypes.c_ushort),
        ("scan_code", ctypes.c_ushort),
        ("flags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("extra_info", ULONG_PTR),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("keyboard", _KeyboardInput)]


class _Input(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", ctypes.c_ulong), ("data", _InputUnion)]


def _keyboard_input(virtual_key: int, flags: int = 0) -> _Input:
    return _Input(
        type=INPUT_KEYBOARD,
        data=_InputUnion(
            keyboard=_KeyboardInput(
                virtual_key=virtual_key,
                scan_code=0,
                flags=flags,
                time=0,
                extra_info=0,
            )
        ),
    )


def _send_copy_shortcut() -> None:
    inputs = (_Input * 4)(
        _keyboard_input(VK_CONTROL),
        _keyboard_input(VK_C),
        _keyboard_input(VK_C, KEYEVENTF_KEYUP),
        _keyboard_input(VK_CONTROL, KEYEVENTF_KEYUP),
    )
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    send_input = user32.SendInput
    send_input.argtypes = (ctypes.c_uint, ctypes.POINTER(_Input), ctypes.c_int)
    send_input.restype = ctypes.c_uint
    sent = send_input(len(inputs), inputs, ctypes.sizeof(_Input))
    if sent != len(inputs):
        raise ctypes.WinError(ctypes.get_last_error())


def _clipboard_sequence_number() -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_sequence = user32.GetClipboardSequenceNumber
    get_sequence.restype = ctypes.c_ulong
    return int(get_sequence())


@dataclass(frozen=True)
class _ClipboardSnapshot:
    formats: tuple[str, ...]
    values: dict[str, bytes]

    @classmethod
    def take(cls, clipboard: QClipboard) -> _ClipboardSnapshot:
        return cls.from_mime_data(clipboard.mimeData(QClipboard.Mode.Clipboard))

    @classmethod
    def from_mime_data(cls, mime: QMimeData) -> _ClipboardSnapshot:
        formats = tuple(mime.formats())
        return cls(
            formats=formats,
            values={mime_type: bytes(mime.data(mime_type).data()) for mime_type in formats},
        )

    def to_mime_data(self) -> QMimeData:
        mime = QMimeData()
        for mime_type in self.formats:
            mime.setData(mime_type, QByteArray(self.values[mime_type]))
        return mime

    def restore(self, clipboard: QClipboard) -> None:
        clipboard.setMimeData(self.to_mime_data(), QClipboard.Mode.Clipboard)


def _control_candidates(
    focused: automation.Control | None, maximum_ancestors: int = _MAX_ANCESTORS
) -> Iterator[automation.Control]:
    current: automation.Control | None = focused
    for _ in range(maximum_ancestors + 1):
        if current is None:
            return
        yield current
        try:
            current = current.GetParentControl()
        except comtypes.COMError:
            return


class Win32SelectionCaptureAdapter:
    """Captures the current selection: UIA TextPattern first, clipboard as fallback.

    Password/protected fields are detected up front via UIA's IsPassword property
    and never trigger a clipboard copy attempt.
    """

    def __init__(self, clipboard_timeout_seconds: float = CLIPBOARD_TIMEOUT_SECONDS) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Win32SelectionCaptureAdapter requires Windows")
        self._clipboard_timeout_seconds = clipboard_timeout_seconds

    def capture(self, max_chars: int = SELECTION_MAX_CHARS) -> SelectionCapture:
        if max_chars <= 0:
            raise ValueError("max_chars must be positive")
        started = time.perf_counter()
        focused = self._safe_get_focused_control()
        if self._is_password_control(focused):
            raise SelectionCaptureError(
                CaptureFailureReason.PROTECTED_APPLICATION,
                "The focused control is a password field.",
                elapsed_ms=_elapsed_ms(started),
            )

        uia_result = self._try_uia(focused, max_chars, started)
        if uia_result is not None:
            return uia_result

        return self._try_clipboard(
            max_chars,
            had_focused_control=focused is not None,
            started=started,
        )

    @staticmethod
    def _safe_get_focused_control() -> automation.Control | None:
        try:
            return automation.GetFocusedControl()
        except comtypes.COMError:
            return None

    @staticmethod
    def _is_password_control(focused: automation.Control | None) -> bool:
        for control in _control_candidates(focused):
            try:
                if control.IsPassword:
                    return True
            except comtypes.COMError:
                continue
        return False

    @staticmethod
    def _try_uia(
        focused: automation.Control | None,
        max_chars: int,
        started: float,
    ) -> SelectionCapture | None:
        for control in _control_candidates(focused):
            try:
                pattern = control.GetPattern(automation.PatternId.TextPattern)
                if pattern is None:
                    continue
                ranges = pattern.GetSelection()
                parts = [text_range.GetText(max_chars + 1) for text_range in ranges]
            except comtypes.COMError:
                continue
            text = "".join(part for part in parts if part)[: max_chars + 1]
            if not text:
                continue
            control_type, control_class = _control_metadata(control)
            return SelectionCapture(
                method=CaptureMethod.UIA,
                text=text,
                control_type=control_type,
                control_class=control_class,
                elapsed_ms=_elapsed_ms(started),
            )
        return None

    def _try_clipboard(
        self,
        max_chars: int,
        *,
        had_focused_control: bool,
        started: float,
    ) -> SelectionCapture:
        app = QGuiApplication.instance()
        if not isinstance(app, QGuiApplication):
            raise SelectionCaptureError(
                CaptureFailureReason.CLIPBOARD_UNAVAILABLE,
                "No GUI application instance is available for clipboard access.",
                elapsed_ms=_elapsed_ms(started),
            )
        clipboard = app.clipboard()
        try:
            snapshot = _ClipboardSnapshot.take(clipboard)
        except RuntimeError as exc:
            raise SelectionCaptureError(
                CaptureFailureReason.CLIPBOARD_UNAVAILABLE,
                "The clipboard contents could not be read.",
                elapsed_ms=_elapsed_ms(started),
            ) from exc
        sequence_before = _clipboard_sequence_number()
        failure: tuple[CaptureFailureReason, str] | None = None
        captured_text = ""
        try:
            try:
                _send_copy_shortcut()
            except OSError:
                failure = (
                    CaptureFailureReason.CLIPBOARD_UNAVAILABLE,
                    "The copy shortcut could not be sent.",
                )
            if failure is None and not self._wait_for_clipboard_change(app, sequence_before):
                failure = (
                    (
                        CaptureFailureReason.CLIPBOARD_TIMEOUT
                        if had_focused_control
                        else CaptureFailureReason.NO_FOCUSED_CONTROL
                    ),
                    (
                        "Copying the selection timed out."
                        if had_focused_control
                        else "No focused text field was found."
                    ),
                )
            if failure is None:
                mime = clipboard.mimeData(QClipboard.Mode.Clipboard)
                if not mime.hasText():
                    failure = (
                        CaptureFailureReason.CLIPBOARD_UNAVAILABLE,
                        "The clipboard does not contain text.",
                    )
                else:
                    captured_text = mime.text()
                    if not captured_text:
                        failure = (
                            CaptureFailureReason.EMPTY_SELECTION,
                            "No text was selected.",
                        )
        finally:
            try:
                snapshot.restore(clipboard)
                app.processEvents()
            except RuntimeError as exc:
                raise SelectionCaptureError(
                    CaptureFailureReason.CLIPBOARD_RESTORE_FAILED,
                    "The previous clipboard contents could not be restored.",
                    elapsed_ms=_elapsed_ms(started),
                    clipboard_restored=False,
                ) from exc

        if failure is not None:
            raise SelectionCaptureError(
                failure[0],
                failure[1],
                elapsed_ms=_elapsed_ms(started),
                clipboard_restored=True,
            )
        return SelectionCapture(
            method=CaptureMethod.CLIPBOARD,
            text=captured_text[: max_chars + 1],
            elapsed_ms=_elapsed_ms(started),
            clipboard_restored=True,
        )

    def _wait_for_clipboard_change(self, app: QGuiApplication, sequence_before: int) -> bool:
        deadline = time.perf_counter() + self._clipboard_timeout_seconds
        while time.perf_counter() < deadline:
            app.processEvents()
            if _clipboard_sequence_number() != sequence_before:
                return True
            time.sleep(0.01)
        return False


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1_000


def _control_metadata(control: automation.Control) -> tuple[str, str]:
    try:
        return control.ControlTypeName, control.ClassName
    except comtypes.COMError:
        return "", ""
