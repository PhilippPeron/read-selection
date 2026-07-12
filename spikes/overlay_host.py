from __future__ import annotations

import argparse
import ctypes
import time
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle

from spikes.common import write_result

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
EXPECTED_GEOMETRY = {
    "expanded": (460, 320, 22),
    "compact": (392, 64, 22),
    "icon": (52, 52, 16),
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("expanded", "compact", "icon"), default="compact")
    parser.add_argument("--duration-ms", type=int, default=700)
    parser.add_argument("--reduce-motion", action="store_true")
    return parser.parse_args()


def _window_ex_style(window_id: int) -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_style = user32.GetWindowLongPtrW
    get_style.argtypes = (ctypes.c_void_p, ctypes.c_int)
    get_style.restype = ctypes.c_ssize_t
    return int(get_style(window_id, GWL_EXSTYLE))


def _foreground_window() -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_foreground = user32.GetForegroundWindow
    get_foreground.restype = ctypes.c_void_p
    return int(get_foreground() or 0)


def main() -> int:
    args = _parse_args()
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication([])
    active_before = _foreground_window()
    engine = QQmlApplicationEngine()
    qml_path = Path(__file__).with_name("overlay.qml")
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        raise RuntimeError("The QML foreground player failed to load.")

    root_object = engine.rootObjects()[0]
    if not isinstance(root_object, QQuickWindow):
        raise TypeError("The QML foreground player root must be a QQuickWindow.")
    window = root_object
    window.setProperty("displayMode", args.mode)
    window.setProperty("reduceMotion", args.reduce_motion)
    window.show()
    transition_deadline = time.perf_counter() + 0.25
    while time.perf_counter() < transition_deadline:
        app.processEvents()
        time.sleep(0.01)

    window_id = int(window.winId())
    ex_style = _window_ex_style(window_id)
    active_after_show = _foreground_window()
    expected_width, expected_height, expected_radius = EXPECTED_GEOMETRY[args.mode]
    geometry_matches = (
        window.width() == expected_width
        and window.height() == expected_height
        and window.property("cornerRadius") == expected_radius
    )
    window_styles_match = bool(
        ex_style & WS_EX_NOACTIVATE and ex_style & WS_EX_TOOLWINDOW and ex_style & WS_EX_TOPMOST
    )
    payload = {
        "success": geometry_matches and window_styles_match,
        "mode": args.mode,
        "geometry": {
            "width": window.width(),
            "height": window.height(),
            "cornerRadius": window.property("cornerRadius"),
            "matchesExpected": geometry_matches,
        },
        "window": {
            "qtFlags": int(window.flags()),
            "extendedStyleHex": hex(ex_style),
            "noActivate": bool(ex_style & WS_EX_NOACTIVATE),
            "toolWindow": bool(ex_style & WS_EX_TOOLWINDOW),
            "topmost": bool(ex_style & WS_EX_TOPMOST),
            "foregroundUnchanged": active_before == active_after_show,
        },
        "reduceMotion": args.reduce_motion,
    }

    QTimer.singleShot(args.duration_ms, app.quit)
    app.exec()
    path = write_result(f"overlay_{args.mode}", payload)
    print(f"result={path}")
    return 0 if payload["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
