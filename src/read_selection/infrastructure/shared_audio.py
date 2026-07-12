from __future__ import annotations

from contextlib import suppress
from multiprocessing import shared_memory

from ..domain.worker_protocol import SharedAudioHandle, SharedMemoryOwner


class SharedAudioLease:
    def __init__(
        self,
        memory: shared_memory.SharedMemory,
        handle: SharedAudioHandle,
        *,
        owns_unlink: bool,
    ) -> None:
        self._memory = memory
        self.handle = handle
        self._owns_unlink = owns_unlink
        self._released = False

    def read_bytes(self) -> bytes:
        buffer = self._memory.buf
        if buffer is None:
            raise RuntimeError("Shared audio has already been closed.")
        return bytes(buffer[: self.handle.size_bytes])

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        if self._owns_unlink:
            with suppress(FileNotFoundError):
                self._memory.unlink()
        self._memory.close()

    @property
    def released(self) -> bool:
        return self._released

    def __enter__(self) -> SharedAudioLease:
        return self

    def __exit__(self, *_args: object) -> None:
        self.release()


def create_shared_audio(pcm_bytes: bytes, sample_rate: int, channels: int) -> SharedAudioLease:
    if channels <= 0:
        raise ValueError(f"channels must be positive, got {channels}")
    if not pcm_bytes:
        raise ValueError("PCM data must not be empty.")
    frame_width = channels * 4
    if frame_width <= 0 or len(pcm_bytes) % frame_width != 0:
        raise ValueError("PCM data must be float32 audio aligned to the channel count")
    memory = shared_memory.SharedMemory(create=True, size=len(pcm_bytes))
    buffer = memory.buf
    if buffer is None:
        memory.close()
        memory.unlink()
        raise RuntimeError("Could not map shared audio.")
    buffer[: len(pcm_bytes)] = pcm_bytes
    handle = SharedAudioHandle(
        name=memory.name,
        size_bytes=len(pcm_bytes),
        sample_rate=sample_rate,
        channels=channels,
        frame_count=len(pcm_bytes) // frame_width,
        owner=SharedMemoryOwner.WORKER,
    )
    return SharedAudioLease(memory, handle, owns_unlink=True)


def open_shared_audio(handle: SharedAudioHandle) -> SharedAudioLease:
    memory = shared_memory.SharedMemory(name=handle.name)
    return SharedAudioLease(memory, handle, owns_unlink=False)


def release_shared_audio(handle: SharedAudioHandle) -> None:
    release_shared_memory_name(handle.name)


def release_shared_memory_name(name: str) -> None:
    with suppress(FileNotFoundError):
        memory = shared_memory.SharedMemory(name=name)
        with suppress(FileNotFoundError):
            memory.unlink()
        memory.close()
