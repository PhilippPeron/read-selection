from __future__ import annotations

import sys
import uuid
from collections.abc import Callable, Iterator

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.application.coordinator import PlaybackCoordinator
from read_selection.domain.models import PlaybackState, SynthesisResult
from read_selection.domain.provider_models import (
    ProviderError,
    ProviderErrorCode,
)
from read_selection.domain.worker_protocol import WorkerAudioEvent, WorkerErrorEvent
from read_selection.infrastructure.fake_tts import (
    FakeProviderController,
)
from read_selection.infrastructure.shared_audio import SharedAudioLease, create_shared_audio
from read_selection.infrastructure.smoke_audio_sink import SmokeAudioSink
from read_selection.presentation.view_models.player_vm import PlayerViewModel


class _FailingProviderController(FakeProviderController):
    def submit_sentence(self, generation_id: str, sentence_index: int, text: str) -> None:
        del generation_id, sentence_index, text
        raise ProviderError(
            ProviderErrorCode.SYNTHESIS_FAILED,
            "The fake provider failed.",
            recoverable=True,
        )


class _RecordingAudioSink:
    def __init__(self) -> None:
        self.played_results: list[SynthesisResult] = []
        self.resume_calls = 0

    def play(self, result: SynthesisResult) -> None:
        self.played_results.append(result)

    def stop(self) -> None:
        pass

    def pause(self) -> None:
        pass

    def resume(self) -> None:
        self.resume_calls += 1

    def connect_finished(self, slot: Callable[[], None]) -> None:
        pass

    def connect_error(self, slot: Callable[[str], None]) -> None:
        pass

    def disconnect_finished(self, slot: Callable[[], None]) -> None:
        pass

    def disconnect_error(self, slot: Callable[[str], None]) -> None:
        pass


class _DeferredProviderController(FakeProviderController):
    def __init__(self) -> None:
        super().__init__()
        self.submitted_indices: list[int] = []
        self._test_leases: dict[str, SharedAudioLease] = {}

    def submit_sentence(self, generation_id: str, sentence_index: int, text: str) -> None:
        del generation_id, text
        self.submitted_indices.append(sentence_index)

    def audio_event(self, generation_id: str, sentence_index: int) -> WorkerAudioEvent:
        lease = create_shared_audio(b"\x00" * 16, sample_rate=4, channels=1)
        self._test_leases[lease.handle.name] = lease
        return WorkerAudioEvent(generation_id, sentence_index, lease.handle)

    def release_audio(self, shared_memory_name: str) -> None:
        lease = self._test_leases.pop(shared_memory_name, None)
        if lease is not None:
            lease.release()

    def shutdown(self) -> None:
        for lease in self._test_leases.values():
            lease.release()
        self._test_leases.clear()
        super().shutdown()


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


@pytest.fixture
def player_parts() -> Iterator[tuple[PlayerViewModel, PlaybackCoordinator, FakeProviderController]]:
    coordinator = PlaybackCoordinator()
    provider = FakeProviderController()
    vm = PlayerViewModel(
        coordinator,
        provider,
        SmokeAudioSink(),
    )
    yield vm, coordinator, provider
    provider.shutdown()


def test_stale_synthesis_failure_is_ignored(
    player_parts: tuple[PlayerViewModel, PlaybackCoordinator, FakeProviderController],
) -> None:
    vm, coordinator, _provider = player_parts
    vm.loadText("Current text.")

    vm._process_provider_event(
        WorkerErrorEvent(
            code="synthesis_failed",
            message="stale failure",
            recoverable=True,
            generation_id=str(uuid.uuid4()),
            sentence_index=0,
        )
    )

    assert coordinator.state == PlaybackState.IDLE
    assert vm.error_message == ""


def test_navigation_while_buffering_restarts_buffering_at_new_sentence(
    player_parts: tuple[PlayerViewModel, PlaybackCoordinator, FakeProviderController],
) -> None:
    vm, coordinator, _provider = player_parts
    vm.loadText("First. Second.")
    coordinator.begin_preparing()
    coordinator.begin_buffering()

    vm.nextSentence()

    assert vm.state_value == "buffering"
    assert vm.current_sentence_index == 1


def test_navigation_while_paused_restarts_buffering_at_new_sentence(
    player_parts: tuple[PlayerViewModel, PlaybackCoordinator, FakeProviderController],
) -> None:
    vm, coordinator, _provider = player_parts
    vm.loadText("First. Second.")
    coordinator.begin_preparing()
    coordinator.begin_buffering()
    coordinator.begin_playing()
    coordinator.pause()

    vm.nextSentence()

    assert coordinator.state == PlaybackState.BUFFERING
    assert vm.current_sentence_index == 1
    assert vm.can_play is False


def test_typed_provider_failure_moves_playback_to_error() -> None:
    coordinator = PlaybackCoordinator()
    provider = _FailingProviderController()
    vm = PlayerViewModel(
        coordinator,
        provider,
        SmokeAudioSink(),
    )
    vm.loadText("Failure.")
    vm.play()

    assert coordinator.state == PlaybackState.ERROR
    assert vm.error_message == "The fake provider failed."
    provider.shutdown()


def test_capture_state_stops_current_playback_and_prepares_replacement(
    player_parts: tuple[PlayerViewModel, PlaybackCoordinator, FakeProviderController],
) -> None:
    vm, coordinator, _provider = player_parts
    vm.loadText("Old text.")
    coordinator.begin_preparing()
    coordinator.begin_buffering()
    coordinator.begin_playing()

    vm.beginCapture()

    assert coordinator.state == PlaybackState.CAPTURING
    assert vm.state_value == "capturing"

    vm.loadText("Replacement text.")
    vm.play()

    assert vm.state_value == "buffering"


def test_capture_failure_returns_player_to_idle(
    player_parts: tuple[PlayerViewModel, PlaybackCoordinator, FakeProviderController],
) -> None:
    vm, coordinator, _provider = player_parts
    vm.beginCapture()

    vm.captureFailed()

    assert coordinator.state == PlaybackState.IDLE


def test_synthesis_completed_while_paused_plays_on_resume() -> None:
    coordinator = PlaybackCoordinator()
    audio = _RecordingAudioSink()
    provider = FakeProviderController()
    vm = PlayerViewModel(
        coordinator,
        provider,
        audio,
    )
    session = coordinator.load_text("First. Second.")
    coordinator.begin_preparing()
    coordinator.begin_buffering()
    coordinator.begin_playing()
    assert coordinator.advance_sentence()

    vm.pause()
    provider.submit_sentence(
        generation_id=str(session.generation_id),
        sentence_index=1,
        text="Second.",
    )
    vm.processPendingProviderEvents()

    assert coordinator.state == PlaybackState.PAUSED
    assert audio.played_results == []

    vm.play()

    assert vm.state_value == "playing"
    assert [result.sentence_index for result in audio.played_results] == [1]
    assert audio.resume_calls == 0
    provider.shutdown()


def test_progressive_dispatch_stops_at_ready_queue_bound_and_resumes() -> None:
    coordinator = PlaybackCoordinator()
    provider = _DeferredProviderController()
    audio = _RecordingAudioSink()
    vm = PlayerViewModel(coordinator, provider, audio)
    session = coordinator.load_text("One. Two. Three. Four. Five.")

    vm.play()

    assert provider.submitted_indices == [0]

    generation_id = str(session.generation_id)
    vm._process_provider_event(provider.audio_event(generation_id, 0))
    vm._process_provider_event(provider.audio_event(generation_id, 1))
    vm._process_provider_event(provider.audio_event(generation_id, 2))

    assert provider.submitted_indices == [0, 1, 2]
    assert [result.sentence_index for result in vm._ready_results] == [1, 2]

    vm._on_audio_finished()

    assert provider.submitted_indices == [0, 1, 2, 3]
    assert [result.sentence_index for result in vm._ready_results] == [2]
    provider.shutdown()
