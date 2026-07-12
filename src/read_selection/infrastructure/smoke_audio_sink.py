from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress

from PySide6.QtCore import QObject, QTimer, Signal

from ..domain.models import SynthesisResult


class SmokeAudioSink(QObject):
    """Timer-based audio sink for smoke tests. No real audio device required."""

    playback_finished = Signal()
    playback_error = Signal(str)

    def __init__(self, delay_ms: int = 50, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._delay_ms = delay_ms
        self._timer: QTimer | None = None
        self._remaining_ms = delay_ms

    def play(self, result: SynthesisResult) -> None:
        self.stop()
        if not result.pcm_bytes:
            self.playback_error.emit("Empty synthesis data")
            return
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._finish)
        self._remaining_ms = self._delay_ms
        self._timer.start(self._delay_ms)

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            with suppress(RuntimeError):
                self._timer.timeout.disconnect(self._finish)
            self._timer.deleteLater()
            self._timer = None
        self._remaining_ms = self._delay_ms

    def pause(self) -> None:
        if self._timer is not None:
            self._remaining_ms = max(0, self._timer.remainingTime())
            self._timer.stop()

    def resume(self) -> None:
        if self._timer is not None:
            self._timer.start(self._remaining_ms)

    def connect_finished(self, slot: Callable[[], None]) -> None:
        self.playback_finished.connect(slot)

    def connect_error(self, slot: Callable[[str], None]) -> None:
        self.playback_error.connect(slot)

    def disconnect_finished(self, slot: Callable[[], None]) -> None:
        with suppress(RuntimeError):
            self.playback_finished.disconnect(slot)

    def disconnect_error(self, slot: Callable[[str], None]) -> None:
        with suppress(RuntimeError):
            self.playback_error.disconnect(slot)

    def _finish(self) -> None:
        timer = self._timer
        self._timer = None
        if timer is not None:
            timer.deleteLater()
        self._remaining_ms = self._delay_ms
        self.playback_finished.emit()
