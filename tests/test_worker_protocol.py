from __future__ import annotations

import pytest

from read_selection.domain.worker_protocol import (
    CancelGenerationCommand,
    InitializeWorkerCommand,
    ProtocolDecodeError,
    ReleaseSharedMemoryCommand,
    SharedAudioHandle,
    SharedMemoryOwner,
    ShutdownWorkerCommand,
    SynthesizeSentenceCommand,
    WorkerAudioEvent,
    WorkerErrorEvent,
    WorkerProgressEvent,
    WorkerReadyEvent,
    command_from_payload,
    command_to_payload,
    event_from_payload,
    event_to_payload,
)


def test_worker_commands_round_trip() -> None:
    commands = (
        InitializeWorkerCommand("supertonic-3", "model", "voices"),
        SynthesizeSentenceCommand("generation", 2, "Hello.", "M1", 8, 1.05, None),
        CancelGenerationCommand("generation"),
        ReleaseSharedMemoryCommand("audio-buffer"),
        ShutdownWorkerCommand(),
    )

    for command in commands:
        assert command_from_payload(command_to_payload(command)) == command


def test_worker_events_round_trip_and_restore_shared_memory_owner() -> None:
    handle = SharedAudioHandle(
        name="audio-buffer",
        size_bytes=16,
        sample_rate=44_100,
        channels=1,
        frame_count=4,
        owner=SharedMemoryOwner.WORKER,
    )
    events = (
        WorkerReadyEvent(44_100, 0.7, 2.0, 1, 32, ("M1",), ("en",)),
        WorkerProgressEvent("loading", "Loading model."),
        WorkerAudioEvent("generation", 0, handle),
        WorkerErrorEvent("synthesis_failed", "Failed.", "generation", 0, True),
    )

    for event in events:
        assert event_from_payload(event_to_payload(event)) == event


def test_protocol_rejects_unknown_payload_kinds() -> None:
    with pytest.raises(ProtocolDecodeError, match="Unknown worker command kind"):
        command_from_payload({"kind": "unknown"})
    with pytest.raises(ProtocolDecodeError, match="Unknown worker event kind"):
        event_from_payload({"kind": "unknown"})


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"text": ""}, "text"),
        ({"sentence_index": -1}, "Sentence index"),
        ({"voice_id": ""}, "Voice ID"),
        ({"speed": 0.49}, "speed"),
        ({"speed": 3.01}, "speed"),
        ({"total_steps": 0}, "steps"),
    ],
)
def test_synthesis_command_rejects_invalid_contract_values(
    changes: dict[str, object],
    message: str,
) -> None:
    values: dict[str, object] = {
        "generation_id": "generation",
        "sentence_index": 0,
        "text": "Hello.",
        "voice_id": "M1",
        "total_steps": 8,
        "speed": 1.0,
        "lang": None,
    }
    values.update(changes)

    with pytest.raises(ValueError, match=message):
        SynthesizeSentenceCommand(**values)  # type: ignore[arg-type]


def test_shared_audio_duration_uses_frame_count() -> None:
    handle = SharedAudioHandle("audio-buffer", 32, 8, 2, 4)

    assert handle.duration_seconds == 0.5
