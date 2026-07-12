from __future__ import annotations

import math
import struct
import time
from collections.abc import Callable

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices

from spikes.common import write_result

TONE_DURATION_SECONDS = 0.25
TONE_FREQUENCY_HZ = 440.0
SOURCE_SAMPLE_RATE = 44_100
SOURCE_CHANNELS = 1
SPIKE_VOLUME = 0.04


def _encoder(sample_format: QAudioFormat.SampleFormat) -> Callable[[float], bytes]:
    if sample_format == QAudioFormat.SampleFormat.UInt8:
        return lambda value: struct.pack("<B", round((value + 1.0) * 127.5))
    if sample_format == QAudioFormat.SampleFormat.Int16:
        return lambda value: struct.pack("<h", round(value * 32_767))
    if sample_format == QAudioFormat.SampleFormat.Int32:
        return lambda value: struct.pack("<i", round(value * 2_147_483_647))
    if sample_format == QAudioFormat.SampleFormat.Float:
        return lambda value: struct.pack("<f", value)
    raise ValueError(f"Unsupported sample format: {sample_format}")


def _source_tone() -> list[float]:
    frames = round(SOURCE_SAMPLE_RATE * TONE_DURATION_SECONDS)
    return [
        math.sin(2 * math.pi * TONE_FREQUENCY_HZ * frame / SOURCE_SAMPLE_RATE)
        for frame in range(frames)
    ]


def _convert_tone(
    source_samples: list[float],
    format_: QAudioFormat,
) -> tuple[QByteArray, dict[str, object]]:
    encode = _encoder(format_.sampleFormat())
    output_frames = round(len(source_samples) * format_.sampleRate() / SOURCE_SAMPLE_RATE)
    output = bytearray()
    for frame in range(output_frames):
        source_position = frame * SOURCE_SAMPLE_RATE / format_.sampleRate()
        left_index = min(int(source_position), len(source_samples) - 1)
        right_index = min(left_index + 1, len(source_samples) - 1)
        fraction = source_position - left_index
        sample = (
            source_samples[left_index] * (1.0 - fraction) + source_samples[right_index] * fraction
        )
        encoded = encode(sample)
        output.extend(encoded * format_.channelCount())
    return QByteArray(bytes(output)), {
        "method": "linear-resample-and-channel-duplicate",
        "sourceFrames": len(source_samples),
        "outputFrames": output_frames,
        "outputBytes": len(output),
    }


def main() -> int:
    app = QGuiApplication([])
    device = QMediaDevices.defaultAudioOutput()
    if device.isNull():
        path = write_result("qt_audio", {"success": False, "error": "No audio output device."})
        print(f"result={path}")
        return 2

    format_ = device.preferredFormat()
    if not device.isFormatSupported(format_):
        path = write_result(
            "qt_audio",
            {"success": False, "error": "The default device rejected its preferred format."},
        )
        print(f"result={path}")
        return 2

    conversion_started = time.perf_counter()
    pcm, conversion = _convert_tone(_source_tone(), format_)
    conversion_ms = (time.perf_counter() - conversion_started) * 1_000
    buffer = QBuffer()
    buffer.setData(pcm)
    if not buffer.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError("Unable to open the PCM buffer.")

    sink = QAudioSink(device, format_)
    sink.setVolume(SPIKE_VOLUME)
    started = time.perf_counter()
    transitions: list[dict[str, object]] = []

    def on_state_changed(state: QAudio.State) -> None:
        transitions.append(
            {
                "elapsedMs": round((time.perf_counter() - started) * 1_000, 3),
                "state": state.name,
                "error": sink.error().name,
            }
        )
        if state == QAudio.State.IdleState:
            QTimer.singleShot(0, app.quit)

    sink.stateChanged.connect(on_state_changed)
    sink.start(buffer)
    QTimer.singleShot(2_000, app.quit)
    app.exec()

    final_error = sink.error()
    sink.stop()
    elapsed_ms = (time.perf_counter() - started) * 1_000
    success = final_error.name in {"NoError", "UnderrunError"}
    payload = {
        "success": success,
        "device": device.description(),
        "sourceFormat": {
            "sampleRate": SOURCE_SAMPLE_RATE,
            "channels": SOURCE_CHANNELS,
            "sampleFormat": "Float",
        },
        "format": {
            "sampleRate": format_.sampleRate(),
            "channels": format_.channelCount(),
            "sampleFormat": format_.sampleFormat().name,
            "bytesPerFrame": format_.bytesPerFrame(),
        },
        "conversion": {
            **conversion,
            "elapsedMs": round(conversion_ms, 3),
        },
        "toneDurationMs": TONE_DURATION_SECONDS * 1_000,
        "elapsedMs": round(elapsed_ms, 3),
        "finalError": final_error.name,
        "transitions": transitions,
    }
    path = write_result("qt_audio", payload)
    print(f"result={path}")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
