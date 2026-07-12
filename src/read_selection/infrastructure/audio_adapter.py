from __future__ import annotations

import struct
from collections.abc import Callable
from contextlib import suppress

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Signal, Slot
from PySide6.QtMultimedia import (
    QAudioFormat,
    QAudioSink,
    QMediaDevices,
    QtAudio,
)

from ..domain.models import SynthesisResult

_SUPPORTED_FORMATS = frozenset(
    {
        QAudioFormat.SampleFormat.UInt8,
        QAudioFormat.SampleFormat.Int16,
        QAudioFormat.SampleFormat.Int32,
        QAudioFormat.SampleFormat.Float,
    }
)


def _encoder(sample_format: QAudioFormat.SampleFormat) -> Callable[[float], bytes]:
    if sample_format == QAudioFormat.SampleFormat.UInt8:
        return lambda v: struct.pack("<B", round((_clamp(v) + 1.0) * 127.5))
    if sample_format == QAudioFormat.SampleFormat.Int16:
        return lambda v: struct.pack("<h", round(_clamp(v) * 32_767))
    if sample_format == QAudioFormat.SampleFormat.Int32:
        return lambda v: struct.pack("<i", round(_clamp(v) * 2_147_483_647))
    if sample_format == QAudioFormat.SampleFormat.Float:
        return lambda v: struct.pack("<f", _clamp(v))
    raise ValueError(f"Unsupported sample format: {sample_format!r}")


def _clamp(value: float) -> float:
    return max(-1.0, min(1.0, value))


class AudioAdapter(QObject):
    """Plays PCM audio via QAudioSink. Must be used on the Qt main thread."""

    playback_finished = Signal()
    playback_error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._sink: QAudioSink | None = None
        self._buffer: QBuffer | None = None

    @Slot(object)
    def play(self, result: SynthesisResult) -> None:
        self.stop()
        if not result.pcm_bytes:
            self.playback_error.emit("Empty synthesis data")
            return
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            self.playback_error.emit("No audio output device")
            return
        fmt = device.preferredFormat()
        if fmt.sampleFormat() not in _SUPPORTED_FORMATS:
            self.playback_error.emit(f"Unsupported device sample format: {fmt.sampleFormat()!r}")
            return
        try:
            pcm_qt = self._convert_pcm(result, fmt)
        except ValueError as exc:
            self.playback_error.emit(str(exc))
            return

        self._buffer = QBuffer()
        self._buffer.setData(pcm_qt)
        if not self._buffer.open(QIODevice.OpenModeFlag.ReadOnly):
            self.playback_error.emit("Cannot open PCM buffer")
            self._cleanup()
            return

        self._sink = QAudioSink(device, fmt)
        self._sink.setVolume(0.5)
        self._sink.stateChanged.connect(self._on_state_changed)
        self._sink.start(self._buffer)

    @Slot()
    def stop(self) -> None:
        """Stop playback. Does NOT emit playback_finished."""
        self._cleanup()

    @Slot()
    def pause(self) -> None:
        """Suspend playback, preserving PCM position."""
        if self._sink is not None and self._sink.state() == QtAudio.State.ActiveState:
            self._sink.suspend()

    @Slot()
    def resume(self) -> None:
        """Resume from suspended position."""
        if self._sink is not None and self._sink.state() == QtAudio.State.SuspendedState:
            self._sink.resume()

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

    def _on_state_changed(self, state: QtAudio.State) -> None:
        if state == QtAudio.State.IdleState:
            self._cleanup()
            self.playback_finished.emit()
        elif state == QtAudio.State.StoppedState and self._sink is not None:
            err = self._sink.error()
            if err not in {QtAudio.Error.NoError, QtAudio.Error.UnderrunError}:
                msg = f"Audio error: {err!r}"
                self._cleanup()
                self.playback_error.emit(msg)

    def _cleanup(self) -> None:
        if self._sink is not None:
            sink = self._sink
            self._sink = None
            with suppress(RuntimeError):
                sink.stateChanged.disconnect(self._on_state_changed)
            sink.stop()
        if self._buffer is not None:
            self._buffer.close()
            self._buffer = None

    @staticmethod
    def _convert_pcm(result: SynthesisResult, fmt: QAudioFormat) -> QByteArray:
        """Linear resample + channel duplicate. Source is 44.1 kHz mono float32."""
        if result.channels != 1:
            raise ValueError(f"Expected mono source PCM, got {result.channels} channels")
        if result.sample_rate <= 0:
            raise ValueError(f"Invalid source sample rate: {result.sample_rate}")
        if len(result.pcm_bytes) % 4 != 0:
            raise ValueError("Float32 PCM byte length must be divisible by four")
        if fmt.sampleRate() <= 0 or fmt.channelCount() <= 0:
            raise ValueError("The output device reported an invalid audio format")
        src_rate = result.sample_rate
        n_src_frames = len(result.pcm_bytes) // 4
        if n_src_frames == 0:
            return QByteArray(b"")
        src_samples = [
            struct.unpack_from("<f", result.pcm_bytes, i * 4)[0] for i in range(n_src_frames)
        ]

        dst_rate = fmt.sampleRate()
        dst_frames = round(n_src_frames * dst_rate / src_rate)
        channels = fmt.channelCount()
        encode = _encoder(fmt.sampleFormat())

        output = bytearray()
        for f in range(dst_frames):
            src_pos = f * src_rate / dst_rate
            li = min(int(src_pos), n_src_frames - 1)
            ri = min(li + 1, n_src_frames - 1)
            frac = src_pos - li
            sample = src_samples[li] * (1.0 - frac) + src_samples[ri] * frac
            output.extend(encode(sample) * channels)

        return QByteArray(bytes(output))
