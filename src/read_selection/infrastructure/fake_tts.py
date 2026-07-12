from __future__ import annotations

import math
import struct
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..domain.models import SynthesisError, SynthesisRequest, SynthesisResult
from ..domain.provider_models import (
    SUPERTONIC_BUILTIN_VOICES,
    SUPERTONIC_DEFAULT_SPEED,
    SUPERTONIC_DEFAULT_VOICE_ID,
    SUPERTONIC_QUALITY_OPTIONS,
    ProviderCapabilities,
    ProviderId,
    ProviderIdentity,
    ProviderKind,
    ProviderSelection,
    ProviderSetupState,
    ProviderSetupStatus,
    SupertonicQualityProfile,
    VoiceOption,
)
from ..domain.worker_protocol import (
    SynthesizeSentenceCommand,
    WorkerAudioEvent,
    WorkerEvent,
    WorkerReadyEvent,
)
from .shared_audio import SharedAudioLease, create_shared_audio

_SAMPLE_RATE = 44_100
_CHANNELS = 1
_BASE_DURATION_SECONDS = 0.3


def _sine_pcm(frequency_hz: float, duration_s: float, sample_rate: int) -> bytes:
    """Generate deterministic mono float32 PCM sine wave."""
    n_frames = round(sample_rate * duration_s)
    buf = bytearray(n_frames * 4)
    for i in range(n_frames):
        value = math.sin(2 * math.pi * frequency_hz * i / sample_rate) * 0.1
        struct.pack_into("<f", buf, i * 4, value)
    return bytes(buf)


class FakeTtsProvider:
    """Deterministic fake TTS: generates a sine wave per sentence.

    Parameters
    ----------
    fail_on_indices:
        Sentence indices that raise SynthesisError (for testing error paths).
    """

    def __init__(self, fail_on_indices: frozenset[int] | None = None) -> None:
        self._fail_on_indices = fail_on_indices or frozenset()

    def synthesize_sync(self, request: SynthesisRequest) -> SynthesisResult:
        if request.sentence_index in self._fail_on_indices:
            raise SynthesisError(
                f"Simulated synthesis failure at sentence {request.sentence_index}"
            )
        frequency = 440.0 * (1.0 + request.sentence_index * 0.1)
        duration = _BASE_DURATION_SECONDS / request.speed
        pcm = _sine_pcm(frequency, duration, _SAMPLE_RATE)
        return SynthesisResult(
            generation_id=request.generation_id,
            sentence_index=request.sentence_index,
            pcm_bytes=pcm,
            sample_rate=_SAMPLE_RATE,
            channels=_CHANNELS,
        )


@dataclass(frozen=True)
class FakeWorkerRuntimeInfo:
    sample_rate: int = _SAMPLE_RATE
    speed_min: float = 0.5
    speed_max: float = 2.0
    step_min: int = 1
    step_max: int = 32
    voice_ids: tuple[str, ...] = ("M1", "M2", "F1")
    language_codes: tuple[str, ...] = ("en", "de", "na")


class FakeWorkerRunner:
    def __init__(self, provider: FakeTtsProvider | None = None) -> None:
        self._provider = provider or FakeTtsProvider()
        self._runtime_info = FakeWorkerRuntimeInfo()
        self._leases: dict[str, SharedAudioLease] = {}
        self._events: list[WorkerEvent] = [
            WorkerReadyEvent(
                sample_rate=self._runtime_info.sample_rate,
                speed_min=self._runtime_info.speed_min,
                speed_max=self._runtime_info.speed_max,
                step_min=self._runtime_info.step_min,
                step_max=self._runtime_info.step_max,
                voice_ids=self._runtime_info.voice_ids,
                language_codes=self._runtime_info.language_codes,
            )
        ]

    @property
    def runtime_info(self) -> FakeWorkerRuntimeInfo:
        return self._runtime_info

    @property
    def is_ready(self) -> bool:
        return True

    def initialize(self, model_dir: str, custom_voice_dir: str) -> None:
        del model_dir, custom_voice_dir

    def synthesize(self, command: SynthesizeSentenceCommand) -> None:
        result = self._provider.synthesize_sync(
            SynthesisRequest(
                text=command.text,
                generation_id=uuid.UUID(command.generation_id),
                sentence_index=command.sentence_index,
                speed=command.speed,
                voice_id=command.voice_id,
                total_steps=command.total_steps,
                lang=command.lang,
            )
        )
        lease = create_shared_audio(result.pcm_bytes, result.sample_rate, result.channels)
        self._leases[lease.handle.name] = lease
        self._events.append(
            WorkerAudioEvent(
                generation_id=command.generation_id,
                sentence_index=command.sentence_index,
                audio=lease.handle,
            )
        )

    def cancel_generation(self, generation_id: str) -> None:
        retained: list[WorkerEvent] = []
        for event in self._events:
            if isinstance(event, WorkerAudioEvent) and event.generation_id == generation_id:
                self.release_audio(event.audio.name)
            else:
                retained.append(event)
        self._events = retained

    def release_audio(self, shared_memory_name: str) -> None:
        lease = self._leases.pop(shared_memory_name, None)
        if lease is not None:
            lease.release()

    def shutdown(self) -> None:
        self._events.clear()
        for lease in self._leases.values():
            lease.release()
        self._leases.clear()

    def poll_events(self) -> list[WorkerEvent]:
        events, self._events = self._events, []
        return events


class FakeProviderController:
    def __init__(self, provider: FakeTtsProvider | None = None) -> None:
        self._runner = FakeWorkerRunner(provider)
        self._selection = ProviderSelection(
            voice_id=SUPERTONIC_DEFAULT_VOICE_ID,
            speed=SUPERTONIC_DEFAULT_SPEED,
        )
        self._status = ProviderSetupStatus(
            state=ProviderSetupState.READY,
            local_size_bytes=1,
            download_size_bytes=1,
        )

    @property
    def status(self) -> ProviderSetupStatus:
        return self._status

    @property
    def provider_error_message(self) -> str:
        return ""

    @property
    def selection(self) -> ProviderSelection:
        return self._selection

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            identity=ProviderIdentity(
                provider_id=ProviderId.SUPERTONIC,
                display_name="Fake Supertonic",
                kind=ProviderKind.LOCAL,
                supports_custom_voice_import=False,
            ),
            supported_languages=("auto", "en", "de", "na"),
            supports_auto_language=True,
            quality_options=SUPERTONIC_QUALITY_OPTIONS,
            speed_min=0.5,
            speed_max=2.0,
            default_speed=SUPERTONIC_DEFAULT_SPEED,
            default_voice_id=SUPERTONIC_DEFAULT_VOICE_ID,
            sample_rate=_SAMPLE_RATE,
        )

    def available_voices(self) -> tuple[VoiceOption, ...]:
        return SUPERTONIC_BUILTIN_VOICES

    def set_voice(self, voice_id: str) -> None:
        if voice_id not in {voice.voice_id for voice in self.available_voices()}:
            raise ValueError(f"Unknown fake voice: {voice_id}")
        self._selection = ProviderSelection(
            voice_id=voice_id,
            language=self._selection.language,
            quality_profile=self._selection.quality_profile,
            speed=self._selection.speed,
        )

    def set_quality(self, profile: SupertonicQualityProfile) -> None:
        self._selection = ProviderSelection(
            voice_id=self._selection.voice_id,
            language=self._selection.language,
            quality_profile=profile,
            speed=self._selection.speed,
        )

    def set_speed(self, speed: float) -> None:
        if not 0.5 <= speed <= 2.0:
            raise ValueError(f"Fake speed is outside 0.5-2.0: {speed}")
        self._selection = ProviderSelection(
            voice_id=self._selection.voice_id,
            language=self._selection.language,
            quality_profile=self._selection.quality_profile,
            speed=speed,
        )

    def ensure_worker_started(self) -> None:
        self._runner.initialize("", "")

    def submit_sentence(self, generation_id: str, sentence_index: int, text: str) -> None:
        self._runner.synthesize(
            SynthesizeSentenceCommand(
                generation_id=generation_id,
                sentence_index=sentence_index,
                text=text,
                voice_id=self._selection.voice_id,
                total_steps=8,
                speed=self._selection.speed,
                lang=None,
            )
        )

    def cancel_generation(self, generation_id: str) -> None:
        self._runner.cancel_generation(generation_id)

    def release_audio(self, shared_memory_name: str) -> None:
        self._runner.release_audio(shared_memory_name)

    def poll(self) -> list[WorkerEvent]:
        return self._runner.poll_events()

    def start_setup(self, *, repair: bool = False) -> None:
        del repair

    def cancel_setup(self) -> None:
        pass

    def remove_assets(self) -> None:
        pass

    def import_custom_voice(self, source_path: Path) -> None:
        del source_path

    def validate_custom_voice_path(self, source_path: Path) -> str | None:
        del source_path
        return "Voice import is unavailable in smoke mode."

    def shutdown(self) -> None:
        self._runner.shutdown()
