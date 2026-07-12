from __future__ import annotations

import argparse
import multiprocessing
import sys
from pathlib import Path


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="read_selection")
    p.add_argument("--smoke-test", action="store_true", help="Full async smoke test")
    p.add_argument("--no-tray", action="store_true", help="No tray, auto-exit window")
    p.add_argument(
        "--auto-exit-ms",
        type=int,
        default=2000,
        help="Auto-exit delay in ms when --no-tray is set",
    )
    return p.parse_args()


def _run_smoke_test() -> int:
    """Full async smoke test: loads QML, exercises playback, exits 0 after COMPLETED."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication

    from read_selection.application.capture_flow import SelectionCaptureFlow
    from read_selection.application.coordinator import PlaybackCoordinator
    from read_selection.infrastructure.diagnostics_adapter import LoggingDiagnosticsAdapter
    from read_selection.infrastructure.fake_tts import FakeProviderController
    from read_selection.infrastructure.null_ports import NullHotkeyPort, NullSelectionCapturePort
    from read_selection.infrastructure.settings_adapter import SettingsAdapter
    from read_selection.infrastructure.smoke_audio_sink import SmokeAudioSink
    from read_selection.presentation.tokens import ThemeViewModel, load_tokens
    from read_selection.presentation.translator import Translator
    from read_selection.presentation.view_models.hotkey_vm import HotkeyViewModel
    from read_selection.presentation.view_models.overlay_vm import OverlayViewModel
    from read_selection.presentation.view_models.player_vm import PlayerViewModel
    from read_selection.presentation.view_models.translator_vm import TranslatorViewModel

    QQuickStyle.setStyle("Basic")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Read Selection Smoke")
    app.setOrganizationName("ReadSelection")

    settings = SettingsAdapter("smoke_test")
    settings.clear()
    translator = Translator("en")
    tokens = load_tokens()
    theme_vm = ThemeViewModel(tokens, reduced_motion=True)

    coordinator = PlaybackCoordinator()
    provider = FakeProviderController()
    audio_sink = SmokeAudioSink(delay_ms=30, parent=app)
    player_vm = PlayerViewModel(coordinator, provider, audio_sink)
    overlay_vm = OverlayViewModel(settings)
    translator_vm = TranslatorViewModel(translator)

    diagnostics = LoggingDiagnosticsAdapter()
    capture_flow = SelectionCaptureFlow(
        NullSelectionCapturePort(), diagnostics, player_vm, parent=app
    )
    hotkey_vm = HotkeyViewModel(NullHotkeyPort(), settings, parent=app)

    engine = QQmlApplicationEngine()
    qml_dir = Path(__file__).parent / "presentation" / "qml"

    ctx = engine.rootContext()
    ctx.setContextProperty("playerVm", player_vm)
    ctx.setContextProperty("overlayVm", overlay_vm)
    ctx.setContextProperty("translatorVm", translator_vm)
    ctx.setContextProperty("themeVm", theme_vm)
    ctx.setContextProperty("hotkeyVm", hotkey_vm)
    ctx.setContextProperty("captureFlow", capture_flow)

    main_qml = qml_dir / "MainWindow.qml"
    engine.load(QUrl.fromLocalFile(str(main_qml)))
    if not engine.rootObjects():
        print("SMOKE FAILED: MainWindow.qml did not load", file=sys.stderr)
        return 1

    overlay_qml = qml_dir / "OverlayWindow.qml"
    engine.load(QUrl.fromLocalFile(str(overlay_qml)))
    if len(engine.rootObjects()) < 2:
        print("SMOKE FAILED: OverlayWindow.qml did not load", file=sys.stderr)
        return 1

    main_root: QQuickWindow | None = None
    overlay_root: QQuickWindow | None = None
    for obj in engine.rootObjects():
        if obj.objectName() == "mainWindow" and isinstance(obj, QQuickWindow):
            main_root = obj
        elif obj.objectName() == "overlayWindow" and isinstance(obj, QQuickWindow):
            overlay_root = obj

    if main_root is None:
        print("SMOKE FAILED: mainWindow root not found", file=sys.stderr)
        return 1
    if overlay_root is None:
        print("SMOKE FAILED: overlayWindow root not found", file=sys.stderr)
        return 1

    for _ in range(10):
        app.processEvents()

    def check_geometry(mode: str, expected_w: int, expected_h: int) -> str | None:
        overlay_vm.setDisplayMode(mode)
        for _ in range(10):
            app.processEvents()
        width = overlay_root.width()
        height = overlay_root.height()
        if width != expected_w or height != expected_h:
            return f"mode={mode}: expected {expected_w}x{expected_h}, got {width}x{height}"
        return None

    for mode, expected_width, expected_height in [
        ("expanded", theme_vm.size_expanded_width, theme_vm.size_expanded_height),
        ("compact", theme_vm.size_compact_width, theme_vm.size_compact_height),
        ("icon", theme_vm.size_icon, theme_vm.size_icon),
    ]:
        err = check_geometry(mode, expected_width, expected_height)
        if err:
            print(f"SMOKE FAILED: geometry {err}", file=sys.stderr)
            return 1

    overlay_vm.setDisplayMode("compact")
    for _ in range(5):
        app.processEvents()

    completed = False
    timed_out = False

    def on_state_changed(state: str) -> None:
        nonlocal completed
        if state == "completed":
            completed = True
            QTimer.singleShot(0, app.quit)

    def on_timeout() -> None:
        nonlocal timed_out
        timed_out = True
        app.quit()

    player_vm.stateChanged.connect(on_state_changed)
    QTimer.singleShot(10_000, on_timeout)
    player_vm.loadText("Hello world. This is sentence two. Smoke test done.")
    player_vm.play()

    app.exec()
    del ctx, engine
    app.processEvents()
    player_vm.shutdown()

    if timed_out:
        print("SMOKE FAILED: timed out before COMPLETED state", file=sys.stderr)
        return 2
    if not completed:
        print("SMOKE FAILED: did not reach COMPLETED state", file=sys.stderr)
        return 3

    print("Smoke test PASSED")
    return 0


def _run_app(no_tray: bool, auto_exit_ms: int) -> int:
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QAction, QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

    from read_selection.application.capture_flow import SelectionCaptureFlow
    from read_selection.application.coordinator import PlaybackCoordinator
    from read_selection.application.supertonic_provider import SupertonicProviderController
    from read_selection.domain.models import DiagnosticEvent
    from read_selection.domain.ports import HotkeyPort, SelectionCapturePort
    from read_selection.domain.provider_models import ProviderSelection
    from read_selection.infrastructure.audio_adapter import AudioAdapter
    from read_selection.infrastructure.diagnostics_adapter import LoggingDiagnosticsAdapter
    from read_selection.infrastructure.hotkey_adapter import Win32HotkeyAdapter
    from read_selection.infrastructure.null_ports import NullHotkeyPort, NullSelectionCapturePort
    from read_selection.infrastructure.selection_capture_adapter import (
        Win32SelectionCaptureAdapter,
    )
    from read_selection.infrastructure.settings_adapter import SettingsAdapter
    from read_selection.infrastructure.single_instance import (
        SingleInstanceError,
        SingleInstanceGuard,
    )
    from read_selection.infrastructure.supertonic_assets import SupertonicAssetManager
    from read_selection.infrastructure.supertonic_runner import SupertonicWorkerRunner
    from read_selection.presentation.tokens import ThemeViewModel, load_tokens
    from read_selection.presentation.translator import Translator
    from read_selection.presentation.view_models.hotkey_vm import HotkeyViewModel
    from read_selection.presentation.view_models.overlay_vm import OverlayViewModel
    from read_selection.presentation.view_models.player_vm import PlayerViewModel
    from read_selection.presentation.view_models.translator_vm import TranslatorViewModel

    QQuickStyle.setStyle("Basic")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(no_tray)
    app.setApplicationName("Read Selection")
    app.setOrganizationName("ReadSelection")

    activation_pending = False
    main_window: QQuickWindow | None = None
    overlay_vm: OverlayViewModel | None = None
    hotkey_port: HotkeyPort | None = None

    def show_main_window() -> None:
        """Show the main window or remember an activation received during startup."""
        nonlocal activation_pending
        if main_window is None or overlay_vm is None:
            activation_pending = True
            return
        activation_pending = False
        overlay_vm.setMainWindowVisible(True)
        main_window.show()
        main_window.raise_()
        main_window.requestActivate()

    guard = SingleInstanceGuard(parent=app)
    guard.activation_requested.connect(show_main_window)
    try:
        if not guard.try_acquire():
            print("Another instance is already running; sent activation request.")
            return 0
    except SingleInstanceError as error:
        print(f"Unable to establish single-instance coordination: {error}", file=sys.stderr)
        return 2

    try:
        settings = SettingsAdapter()
        translator = Translator(settings.get_language())
        tokens = load_tokens()
        theme_vm = ThemeViewModel(tokens)

        coordinator = PlaybackCoordinator()
        provider = SupertonicProviderController(
            SupertonicAssetManager(),
            SupertonicWorkerRunner(),
            ProviderSelection(
                voice_id=settings.get_supertonic_voice_id(),
                quality_profile=settings.get_supertonic_quality(),
                speed=settings.get_supertonic_speed(),
            ),
        )
        audio_sink = AudioAdapter(app)
        player_vm = PlayerViewModel(coordinator, provider, audio_sink)
        overlay_vm = OverlayViewModel(settings)
        overlay_vm.setHasTray(not no_tray)
        translator_vm = TranslatorViewModel(translator)

        translator_vm.languageChanged.connect(settings.set_language)

        diagnostics = LoggingDiagnosticsAdapter()
        capture_port: SelectionCapturePort
        if sys.platform == "win32":
            hotkey_port = Win32HotkeyAdapter(app)
            capture_port = Win32SelectionCaptureAdapter()
        else:
            hotkey_port = NullHotkeyPort()
            capture_port = NullSelectionCapturePort()

        capture_flow = SelectionCaptureFlow(capture_port, diagnostics, player_vm, parent=app)
        hotkey_vm = HotkeyViewModel(hotkey_port, settings, parent=app)
        hotkey_port.connect_triggered(capture_flow.triggerCapture)
        app.aboutToQuit.connect(player_vm.shutdown)

        def _persist_provider_selection() -> None:
            settings.set_supertonic_voice_id(provider.selection.voice_id)
            settings.set_supertonic_quality(provider.selection.quality_profile)
            settings.set_supertonic_speed(provider.selection.speed)

        player_vm.speedChanged.connect(lambda _value: _persist_provider_selection())
        player_vm.selectedVoiceIndexChanged.connect(lambda _index: _persist_provider_selection())
        player_vm.selectedQualityIndexChanged.connect(lambda _index: _persist_provider_selection())

        def _show_overlay_on_feedback() -> None:
            if overlay_vm is not None:
                overlay_vm.setOverlayVisible(True)

        capture_flow.feedbackRequested.connect(_show_overlay_on_feedback)

        def _show_capture_message(*_args: object) -> None:
            if overlay_vm is not None:
                overlay_vm.setDisplayMode("expanded")

        capture_flow.captureFailed.connect(_show_capture_message)
        capture_flow.largeSelectionPending.connect(_show_capture_message)

        registration_error = hotkey_vm.initial_register()
        if registration_error is not None:
            diagnostics.record(
                DiagnosticEvent(
                    code="hotkey.registration_failed",
                    message="Global hotkey registration failed at startup",
                    context={"reason": registration_error.reason.value},
                )
            )

        engine = QQmlApplicationEngine()
        qml_dir = Path(__file__).parent / "presentation" / "qml"

        ctx = engine.rootContext()
        ctx.setContextProperty("playerVm", player_vm)
        ctx.setContextProperty("overlayVm", overlay_vm)
        ctx.setContextProperty("translatorVm", translator_vm)
        ctx.setContextProperty("themeVm", theme_vm)
        ctx.setContextProperty("hotkeyVm", hotkey_vm)
        ctx.setContextProperty("captureFlow", capture_flow)

        main_qml = qml_dir / "MainWindow.qml"
        engine.load(QUrl.fromLocalFile(str(main_qml)))
        if not engine.rootObjects():
            print("Failed to load MainWindow.qml", file=sys.stderr)
            return 1

        overlay_qml = qml_dir / "OverlayWindow.qml"
        engine.load(QUrl.fromLocalFile(str(overlay_qml)))
        if len(engine.rootObjects()) < 2:
            print("Failed to load OverlayWindow.qml", file=sys.stderr)
            return 1

        overlay_window: QQuickWindow | None = None
        for root in engine.rootObjects():
            if root.objectName() == "mainWindow" and isinstance(root, QQuickWindow):
                main_window = root
            elif root.objectName() == "overlayWindow" and isinstance(root, QQuickWindow):
                overlay_window = root
        if main_window is None or overlay_window is None:
            print("QML roots must be QQuickWindow instances", file=sys.stderr)
            return 1

        if activation_pending:
            show_main_window()

        tray: QSystemTrayIcon | None = None
        pause_resume_action: QAction | None = None

        if not no_tray:
            tray = QSystemTrayIcon(app)
            style = app.style()
            tray.setIcon(
                QIcon.fromTheme(
                    "audio-x-generic",
                    style.standardIcon(QStyle.StandardPixmap.SP_MediaPlay),
                )
            )
            tray.setToolTip(translator.tr("app.title"))

            tray_menu = QMenu()
            show_action = QAction(translator.tr("tray.show"))
            pause_action = QAction(translator.tr("tray.pause"))
            pause_action.setEnabled(False)
            stop_action = QAction(translator.tr("tray.stop"))
            quit_action = QAction(translator.tr("tray.quit"))

            pause_resume_action = pause_action

            def _on_state_changed(state: str) -> None:
                if pause_resume_action is None:
                    return
                if state == "playing":
                    pause_resume_action.setText(translator.tr("tray.pause"))
                    pause_resume_action.setEnabled(True)
                elif state == "paused":
                    pause_resume_action.setText(translator.tr("tray.resume"))
                    pause_resume_action.setEnabled(True)
                else:
                    pause_resume_action.setEnabled(False)

            player_vm.stateChanged.connect(_on_state_changed)

            def _update_tray_language(_language: str) -> None:
                show_action.setText(translator.tr("tray.show"))
                stop_action.setText(translator.tr("tray.stop"))
                quit_action.setText(translator.tr("tray.quit"))
                tray.setToolTip(translator.tr("app.title"))
                _on_state_changed(player_vm.state_value)

            translator_vm.languageChanged.connect(_update_tray_language)

            def _on_pause_resume() -> None:
                if player_vm.isPlaying:
                    player_vm.pause()
                else:
                    player_vm.play()

            show_action.triggered.connect(show_main_window)
            pause_action.triggered.connect(_on_pause_resume)
            stop_action.triggered.connect(player_vm.stop)
            quit_action.triggered.connect(app.quit)

            tray_menu.addAction(show_action)
            tray_menu.addAction(pause_action)
            tray_menu.addAction(stop_action)
            tray_menu.addSeparator()
            tray_menu.addAction(quit_action)
            tray.setContextMenu(tray_menu)
            tray.show()

        if no_tray:
            QTimer.singleShot(auto_exit_ms, app.quit)

        return app.exec()
    finally:
        if hotkey_port is not None:
            hotkey_port.unregister()
        guard.release()


def main() -> int:
    multiprocessing.freeze_support()
    args = _parse_args()
    if args.smoke_test:
        return _run_smoke_test()
    return _run_app(no_tray=args.no_tray, auto_exit_ms=args.auto_exit_ms)


if __name__ == "__main__":
    raise SystemExit(main())
