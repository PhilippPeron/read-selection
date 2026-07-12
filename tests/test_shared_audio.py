from __future__ import annotations

import struct
from multiprocessing import shared_memory

import pytest

from read_selection.domain.worker_protocol import SharedMemoryOwner
from read_selection.infrastructure.shared_audio import create_shared_audio, open_shared_audio


def test_reader_closes_without_unlinking_and_owner_unlinks() -> None:
    pcm_bytes = struct.pack("<4f", 0.0, 0.25, -0.25, 0.5)
    owner = create_shared_audio(pcm_bytes, sample_rate=2, channels=1)
    handle = owner.handle

    assert handle.owner == SharedMemoryOwner.WORKER
    assert handle.frame_count == 4

    with open_shared_audio(handle) as reader:
        assert reader.read_bytes() == pcm_bytes

    reopened = shared_memory.SharedMemory(name=handle.name)
    reopened.close()

    owner.release()
    owner.release()

    with pytest.raises(FileNotFoundError):
        shared_memory.SharedMemory(name=handle.name)


@pytest.mark.parametrize(
    ("pcm_bytes", "channels", "message"),
    [
        (b"", 1, "must not be empty"),
        (b"\x00" * 4, 0, "channels must be positive"),
        (b"\x00" * 4, 2, "aligned"),
    ],
)
def test_create_shared_audio_rejects_invalid_pcm(
    pcm_bytes: bytes,
    channels: int,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        create_shared_audio(pcm_bytes, sample_rate=44_100, channels=channels)
