from __future__ import annotations

import argparse
import ctypes
import re
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass

import uiautomation as automation
from PySide6.QtCore import QByteArray, QMimeData
from PySide6.QtGui import QClipboard, QGuiApplication

from spikes.common import write_result

MAX_SELECTION_CHARS = 100_000
CLIPBOARD_TIMEOUT_SECONDS = 1.5


@dataclass(frozen=True)
class SelectionCapture:
    method: str
    text: str
    elapsed_ms: float
    control_type: str
    control_class: str

    def diagnostic_payload(self) -> dict[str, object]:
        payload = asdict(self)
        payload.pop("text")
        payload["textLength"] = len(self.text)
        return payload


@dataclass(frozen=True)
class ClipboardSnapshot:
    formats: tuple[str, ...]
    values: dict[str, bytes]

    @classmethod
    def take(cls, clipboard: QClipboard) -> ClipboardSnapshot:
        mime = clipboard.mimeData(QClipboard.Mode.Clipboard)
        formats = tuple(mime.formats())
        return cls(
            formats=formats,
            values={mime_type: bytes(mime.data(mime_type).data()) for mime_type in formats},
        )

    def restore(self, clipboard: QClipboard) -> None:
        mime = QMimeData()
        for mime_type in self.formats:
            mime.setData(mime_type, QByteArray(self.values[mime_type]))
        clipboard.setMimeData(mime, QClipboard.Mode.Clipboard)


def _control_candidates(
    focused: automation.Control | None, maximum_ancestors: int = 8
) -> Iterator[automation.Control]:
    current: automation.Control | None = focused
    for _ in range(maximum_ancestors + 1):
        if current is None:
            return
        yield current
        current = current.GetParentControl()


def capture_uia_selection(max_chars: int = MAX_SELECTION_CHARS) -> SelectionCapture | None:
    started = time.perf_counter()
    focused = automation.GetFocusedControl()
    for control in _control_candidates(focused):
        pattern = control.GetPattern(automation.PatternId.TextPattern)
        if pattern is None:
            continue
        ranges = pattern.GetSelection()
        selected_parts = [text_range.GetText(max_chars + 1) for text_range in ranges]
        text = "".join(part for part in selected_parts if part)
        if not text:
            continue
        return SelectionCapture(
            method="uia-text-pattern",
            text=text,
            elapsed_ms=(time.perf_counter() - started) * 1_000,
            control_type=control.ControlTypeName,
            control_class=control.ClassName,
        )
    return None


ULONG_PTR = ctypes.c_size_t
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
VK_CONTROL = 0x11
VK_C = 0x43


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("virtual_key", ctypes.c_ushort),
        ("scan_code", ctypes.c_ushort),
        ("flags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("extra_info", ULONG_PTR),
    ]


class InputUnion(ctypes.Union):
    _fields_ = [("keyboard", KeyboardInput)]


class Input(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", ctypes.c_ulong), ("data", InputUnion)]


def _keyboard_input(virtual_key: int, flags: int = 0) -> Input:
    return Input(
        type=INPUT_KEYBOARD,
        data=InputUnion(
            keyboard=KeyboardInput(
                virtual_key=virtual_key,
                scan_code=0,
                flags=flags,
                time=0,
                extra_info=0,
            )
        ),
    )


def _send_copy_shortcut() -> None:
    inputs = (Input * 4)(
        _keyboard_input(VK_CONTROL),
        _keyboard_input(VK_C),
        _keyboard_input(VK_C, KEYEVENTF_KEYUP),
        _keyboard_input(VK_CONTROL, KEYEVENTF_KEYUP),
    )
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    send_input = user32.SendInput
    send_input.argtypes = (ctypes.c_uint, ctypes.POINTER(Input), ctypes.c_int)
    send_input.restype = ctypes.c_uint
    sent = send_input(len(inputs), inputs, ctypes.sizeof(Input))
    if sent != len(inputs):
        raise ctypes.WinError(ctypes.get_last_error())


def _clipboard_sequence_number() -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_sequence = user32.GetClipboardSequenceNumber
    get_sequence.restype = ctypes.c_ulong
    return int(get_sequence())


def capture_clipboard_selection(
    app: QGuiApplication,
    max_chars: int = MAX_SELECTION_CHARS,
) -> SelectionCapture | None:
    clipboard = app.clipboard()
    snapshot = ClipboardSnapshot.take(clipboard)
    sequence_before = _clipboard_sequence_number()
    started = time.perf_counter()
    try:
        _send_copy_shortcut()
        deadline = time.perf_counter() + CLIPBOARD_TIMEOUT_SECONDS
        while time.perf_counter() < deadline:
            app.processEvents()
            if _clipboard_sequence_number() != sequence_before:
                break
            time.sleep(0.01)
        else:
            raise TimeoutError("The source application did not update the clipboard.")

        mime = clipboard.mimeData(QClipboard.Mode.Clipboard)
        if not mime.hasText():
            return None
        text = mime.text()
        if not text:
            return None
        return SelectionCapture(
            method="clipboard-copy",
            text=text[: max_chars + 1],
            elapsed_ms=(time.perf_counter() - started) * 1_000,
            control_type="",
            control_class="",
        )
    finally:
        snapshot.restore(clipboard)
        app.processEvents()


def clipboard_restoration_self_test(app: QGuiApplication) -> dict[str, object]:
    clipboard = app.clipboard()
    original = ClipboardSnapshot.take(clipboard)
    fixture = {
        "text/plain": b"Read Selection clipboard fixture",
        "text/html": b"<p><strong>Read Selection</strong> clipboard fixture</p>",
        "application/x-read-selection-test": bytes(range(32)),
    }
    try:
        fixture_mime = QMimeData()
        for mime_type, value in fixture.items():
            fixture_mime.setData(mime_type, QByteArray(value))
        clipboard.setMimeData(fixture_mime, QClipboard.Mode.Clipboard)
        app.processEvents()

        snapshot = ClipboardSnapshot.take(clipboard)
        replacement = QMimeData()
        replacement.setText("temporary replacement")
        clipboard.setMimeData(replacement, QClipboard.Mode.Clipboard)
        app.processEvents()

        snapshot.restore(clipboard)
        app.processEvents()
        restored = ClipboardSnapshot.take(clipboard)
        matches = all(restored.values.get(key) == value for key, value in fixture.items())
        return {
            "success": matches,
            "fixtureFormats": sorted(fixture),
            "restoredFormats": sorted(restored.formats),
            "limitation": (
                "The Qt snapshot eagerly materializes formats; delayed-rendering ownership "
                "semantics are not preserved."
            ),
        }
    finally:
        original.restore(clipboard)
        app.processEvents()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=("uia", "clipboard", "clipboard-self-test"),
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0,
        help="Seconds to wait so a manual target can receive focus.",
    )
    parser.add_argument("--show-text", action="store_true")
    parser.add_argument(
        "--target-label",
        help="Persist redacted diagnostics for an explicit compatibility-matrix target.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    existing_app = QGuiApplication.instance()
    if existing_app is None:
        app = QGuiApplication([])
    elif isinstance(existing_app, QGuiApplication):
        app = existing_app
    else:
        raise RuntimeError("A non-GUI Qt application already exists.")
    if args.delay:
        time.sleep(args.delay)

    if args.mode == "clipboard-self-test":
        payload = clipboard_restoration_self_test(app)
        path = write_result("clipboard_restoration", {"clipboard": payload})
        print(f"result={path}")
        return 0 if payload["success"] else 1

    result = capture_uia_selection() if args.mode == "uia" else capture_clipboard_selection(app)

    if result is None:
        if args.target_label:
            result_name = re.sub(r"[^a-z0-9]+", "_", args.target_label.lower()).strip("_")
            write_result(
                f"selection_{result_name}",
                {"success": False, "target": args.target_label, "error": "No selection captured."},
            )
        print("No non-empty selected text was captured.")
        return 2

    diagnostic_payload = result.diagnostic_payload()
    print(diagnostic_payload)
    if args.target_label:
        result_name = re.sub(r"[^a-z0-9]+", "_", args.target_label.lower()).strip("_")
        path = write_result(
            f"selection_{result_name}",
            {
                "success": True,
                "target": args.target_label,
                "capture": diagnostic_payload,
            },
        )
        print(f"result={path}")
    if args.show_text:
        print(result.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
