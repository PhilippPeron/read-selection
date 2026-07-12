from __future__ import annotations

from PySide6.QtMultimedia import QAudioFormat

from spikes.qt_audio_sink import (
    SOURCE_SAMPLE_RATE,
    TONE_DURATION_SECONDS,
    _convert_tone,
    _source_tone,
)


def test_supertonic_shape_converts_to_device_shape() -> None:
    format_ = QAudioFormat()
    format_.setSampleRate(48_000)
    format_.setChannelCount(2)
    format_.setSampleFormat(QAudioFormat.SampleFormat.Float)

    source = _source_tone()
    pcm, conversion = _convert_tone(source, format_)

    assert len(source) == round(SOURCE_SAMPLE_RATE * TONE_DURATION_SECONDS)
    assert conversion["outputFrames"] == round(48_000 * TONE_DURATION_SECONDS)
    assert pcm.size() == round(48_000 * TONE_DURATION_SECONDS) * 2 * 4
