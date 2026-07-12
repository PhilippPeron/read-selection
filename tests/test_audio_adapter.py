from __future__ import annotations

import struct
import uuid

import pytest
from PySide6.QtMultimedia import QAudioFormat

from read_selection.domain.models import SynthesisResult
from read_selection.infrastructure.audio_adapter import AudioAdapter


def _format() -> QAudioFormat:
    output = QAudioFormat()
    output.setSampleRate(48_000)
    output.setChannelCount(2)
    output.setSampleFormat(QAudioFormat.SampleFormat.Float)
    return output


def _result(
    *,
    pcm_bytes: bytes = struct.pack("<ff", -1.0, 1.0),
    sample_rate: int = 44_100,
    channels: int = 1,
) -> SynthesisResult:
    return SynthesisResult(
        generation_id=uuid.uuid4(),
        sentence_index=0,
        pcm_bytes=pcm_bytes,
        sample_rate=sample_rate,
        channels=channels,
    )


def test_convert_pcm_rejects_non_mono_source() -> None:
    with pytest.raises(ValueError, match="Expected mono"):
        AudioAdapter._convert_pcm(_result(channels=2), _format())


def test_convert_pcm_rejects_non_positive_source_rate() -> None:
    with pytest.raises(ValueError, match="source sample rate"):
        AudioAdapter._convert_pcm(_result(sample_rate=0), _format())


def test_convert_pcm_rejects_misaligned_float_bytes() -> None:
    with pytest.raises(ValueError, match="divisible by four"):
        AudioAdapter._convert_pcm(_result(pcm_bytes=b"\x00"), _format())


def test_convert_pcm_rejects_invalid_output_format() -> None:
    output = _format()
    output.setChannelCount(0)

    with pytest.raises(ValueError, match="invalid audio format"):
        AudioAdapter._convert_pcm(_result(), output)
