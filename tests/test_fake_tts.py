from __future__ import annotations

import uuid

import pytest

from read_selection.domain.models import SynthesisError, SynthesisRequest
from read_selection.infrastructure.fake_tts import FakeTtsProvider


def test_synthesis_returns_result() -> None:
    provider = FakeTtsProvider()
    gen_id = uuid.uuid4()
    result = provider.synthesize_sync(SynthesisRequest("Hello.", gen_id, 0))
    assert result.generation_id == gen_id
    assert result.sentence_index == 0
    assert len(result.pcm_bytes) > 0
    assert result.sample_rate == 44_100
    assert result.channels == 1


def test_synthesis_is_deterministic() -> None:
    provider = FakeTtsProvider()
    gen_id = uuid.uuid4()
    r1 = provider.synthesize_sync(SynthesisRequest("Same text.", gen_id, 0))
    r2 = provider.synthesize_sync(SynthesisRequest("Same text.", gen_id, 0))
    assert r1.pcm_bytes == r2.pcm_bytes


def test_different_sentences_produce_different_pcm() -> None:
    provider = FakeTtsProvider()
    gen_id = uuid.uuid4()
    r0 = provider.synthesize_sync(SynthesisRequest("First.", gen_id, 0))
    r1 = provider.synthesize_sync(SynthesisRequest("First.", gen_id, 1))
    assert r0.pcm_bytes != r1.pcm_bytes


def test_generation_id_preserved() -> None:
    provider = FakeTtsProvider()
    gen_id = uuid.uuid4()
    result = provider.synthesize_sync(SynthesisRequest("Text.", gen_id, 2))
    assert result.generation_id == gen_id
    assert result.sentence_index == 2


def test_speed_2x_halves_pcm_duration() -> None:
    provider = FakeTtsProvider()
    gen_id = uuid.uuid4()
    r1 = provider.synthesize_sync(SynthesisRequest("Hello.", gen_id, 0, speed=1.0))
    r2 = provider.synthesize_sync(SynthesisRequest("Hello.", gen_id, 0, speed=2.0))
    assert len(r2.pcm_bytes) == len(r1.pcm_bytes) // 2


def test_speed_0_5x_doubles_pcm_duration() -> None:
    provider = FakeTtsProvider()
    gen_id = uuid.uuid4()
    r1 = provider.synthesize_sync(SynthesisRequest("Hello.", gen_id, 0, speed=1.0))
    r2 = provider.synthesize_sync(SynthesisRequest("Hello.", gen_id, 0, speed=0.5))
    assert len(r2.pcm_bytes) == len(r1.pcm_bytes) * 2


def test_synthesis_request_speed_validation() -> None:
    gen_id = uuid.uuid4()
    with pytest.raises(ValueError, match="speed"):
        SynthesisRequest("text", gen_id, 0, speed=0.1)
    with pytest.raises(ValueError, match="speed"):
        SynthesisRequest("text", gen_id, 0, speed=5.0)


def test_fail_on_indices_raises_synthesis_error() -> None:
    provider = FakeTtsProvider(fail_on_indices=frozenset({1}))
    gen_id = uuid.uuid4()
    result = provider.synthesize_sync(SynthesisRequest("First.", gen_id, 0))
    assert len(result.pcm_bytes) > 0
    with pytest.raises(SynthesisError, match="sentence 1"):
        provider.synthesize_sync(SynthesisRequest("Second.", gen_id, 1))
