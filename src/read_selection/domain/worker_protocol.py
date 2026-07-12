from __future__ import annotations

import enum
from dataclasses import asdict, dataclass
from typing import Any, cast


class SharedMemoryOwner(enum.Enum):
    WORKER = "worker"
    MAIN_PROCESS = "main_process"


@dataclass(frozen=True)
class SharedAudioHandle:
    name: str
    size_bytes: int
    sample_rate: int
    channels: int
    frame_count: int
    owner: SharedMemoryOwner = SharedMemoryOwner.MAIN_PROCESS

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("Shared-memory name must not be empty.")
        if self.size_bytes <= 0:
            raise ValueError("Shared audio must contain at least one byte.")
        if self.sample_rate <= 0 or self.channels <= 0 or self.frame_count <= 0:
            raise ValueError("Shared audio metadata must be positive.")

    @property
    def duration_seconds(self) -> float:
        if self.sample_rate <= 0:
            return 0.0
        return self.frame_count / self.sample_rate


@dataclass(frozen=True)
class InitializeWorkerCommand:
    model_name: str
    model_dir: str
    custom_voice_dir: str


@dataclass(frozen=True)
class SynthesizeSentenceCommand:
    generation_id: str
    sentence_index: int
    text: str
    voice_id: str
    total_steps: int
    speed: float
    lang: str | None

    def __post_init__(self) -> None:
        if not self.text:
            raise ValueError("Synthesis text must not be empty.")
        if self.sentence_index < 0:
            raise ValueError("Sentence index must not be negative.")
        if not self.voice_id:
            raise ValueError("Voice ID must not be empty.")
        if not 0.5 <= self.speed <= 3.0:
            raise ValueError("Synthesis speed is outside the supported contract range.")
        if self.total_steps <= 0:
            raise ValueError("Synthesis steps must be positive.")


@dataclass(frozen=True)
class CancelGenerationCommand:
    generation_id: str


@dataclass(frozen=True)
class ReleaseSharedMemoryCommand:
    name: str


@dataclass(frozen=True)
class ShutdownWorkerCommand:
    pass


WorkerCommand = (
    InitializeWorkerCommand
    | SynthesizeSentenceCommand
    | CancelGenerationCommand
    | ReleaseSharedMemoryCommand
    | ShutdownWorkerCommand
)


@dataclass(frozen=True)
class WorkerReadyEvent:
    sample_rate: int
    speed_min: float
    speed_max: float
    step_min: int
    step_max: int
    voice_ids: tuple[str, ...]
    language_codes: tuple[str, ...]


@dataclass(frozen=True)
class WorkerProgressEvent:
    stage: str
    message: str


@dataclass(frozen=True)
class WorkerAudioEvent:
    generation_id: str
    sentence_index: int
    audio: SharedAudioHandle


@dataclass(frozen=True)
class WorkerErrorEvent:
    code: str
    message: str
    generation_id: str | None = None
    sentence_index: int | None = None
    recoverable: bool = True


WorkerEvent = WorkerReadyEvent | WorkerProgressEvent | WorkerAudioEvent | WorkerErrorEvent


class ProtocolDecodeError(ValueError):
    pass


def command_to_payload(command: WorkerCommand) -> dict[str, Any]:
    payload = asdict(command)
    if isinstance(command, InitializeWorkerCommand):
        payload["kind"] = "initialize"
    elif isinstance(command, SynthesizeSentenceCommand):
        payload["kind"] = "synthesize"
    elif isinstance(command, CancelGenerationCommand):
        payload["kind"] = "cancel"
    elif isinstance(command, ReleaseSharedMemoryCommand):
        payload["kind"] = "release_audio"
    else:
        payload["kind"] = "shutdown"
    return payload


def command_from_payload(payload: dict[str, Any]) -> WorkerCommand:
    kind = payload.get("kind")
    data = dict(payload)
    data.pop("kind", None)
    if kind == "initialize":
        return InitializeWorkerCommand(**data)
    if kind == "synthesize":
        return SynthesizeSentenceCommand(**data)
    if kind == "cancel":
        return CancelGenerationCommand(**data)
    if kind == "release_audio":
        return ReleaseSharedMemoryCommand(**data)
    if kind == "shutdown":
        return ShutdownWorkerCommand()
    raise ProtocolDecodeError(f"Unknown worker command kind: {kind!r}")


def event_to_payload(event: WorkerEvent) -> dict[str, Any]:
    payload = asdict(event)
    if isinstance(event, WorkerReadyEvent):
        payload["kind"] = "ready"
    elif isinstance(event, WorkerProgressEvent):
        payload["kind"] = "progress"
    elif isinstance(event, WorkerAudioEvent):
        payload["kind"] = "audio"
        payload["audio"]["owner"] = event.audio.owner.value
    else:
        payload["kind"] = "error"
    return payload


def event_from_payload(payload: dict[str, Any]) -> WorkerEvent:
    kind = payload.get("kind")
    data = dict(payload)
    data.pop("kind", None)
    if kind == "ready":
        return WorkerReadyEvent(**data)
    if kind == "progress":
        return WorkerProgressEvent(**data)
    if kind == "audio":
        audio_data = cast(dict[str, Any], data["audio"])
        data["audio"] = SharedAudioHandle(
            name=str(audio_data["name"]),
            size_bytes=int(audio_data["size_bytes"]),
            sample_rate=int(audio_data["sample_rate"]),
            channels=int(audio_data["channels"]),
            frame_count=int(audio_data["frame_count"]),
            owner=SharedMemoryOwner(
                str(audio_data.get("owner", SharedMemoryOwner.MAIN_PROCESS.value))
            ),
        )
        return WorkerAudioEvent(**data)
    if kind == "error":
        return WorkerErrorEvent(**data)
    raise ProtocolDecodeError(f"Unknown worker event kind: {kind!r}")
