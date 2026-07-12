from __future__ import annotations

import math
import uuid
from pathlib import Path
from typing import Final

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from ...application.coordinator import PlaybackCoordinator
from ...domain.models import PlaybackState, SynthesisResult
from ...domain.ports import AudioSinkPort, ProviderControllerPort
from ...domain.provider_models import (
    ProviderError,
    ProviderSetupState,
    quality_option_for_profile,
)
from ...domain.worker_protocol import WorkerAudioEvent, WorkerErrorEvent, WorkerEvent
from ...infrastructure.shared_audio import open_shared_audio

_READY_QUEUE_LIMIT: Final[int] = 2
_READY_QUEUE_SECONDS_LIMIT: Final[float] = 15.0
_PROVIDER_POLL_MS: Final[int] = 25


class PlayerViewModel(QObject):
    stateChanged = Signal(str)
    currentSentenceIndexChanged = Signal(int)
    currentSentenceTextChanged = Signal(str)
    sentenceCountChanged = Signal(int)
    speedChanged = Signal(float)
    canPlayChanged = Signal(bool)
    canPauseChanged = Signal(bool)
    canStopChanged = Signal(bool)
    canPrevChanged = Signal(bool)
    canNextChanged = Signal(bool)
    isPlayingChanged = Signal(bool)
    errorMessageChanged = Signal(str)
    providerStateChanged = Signal(str)
    providerReadyChanged = Signal(bool)
    providerStatusTextChanged = Signal(str)
    providerProgressChanged = Signal(float)
    providerProgressVisibleChanged = Signal(bool)
    providerLocalSizeTextChanged = Signal(str)
    providerDownloadSizeTextChanged = Signal(str)
    voiceOptionsChanged = Signal()
    selectedVoiceIndexChanged = Signal(int)
    qualityOptionsChanged = Signal()
    selectedQualityIndexChanged = Signal(int)
    providerSummaryChanged = Signal(str)

    def __init__(
        self,
        coordinator: PlaybackCoordinator,
        provider: ProviderControllerPort,
        audio_sink: AudioSinkPort,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._provider = provider
        self._audio = audio_sink
        self._audio.connect_finished(self._on_audio_finished)
        self._audio.connect_error(self._on_audio_error)
        self._speed = provider.selection.speed
        self._state_str = PlaybackState.IDLE.value
        self._error_message = ""
        self._ready_results: list[SynthesisResult] = []
        self._ready_duration_seconds = 0.0
        self._inflight_sentence_index: int | None = None
        self._next_request_index = 0
        self._current_result: SynthesisResult | None = None
        self._defer_speed_boundary = False
        self._provider_state = provider.status.state.value
        self._provider_status_text = self._format_provider_status()
        self._provider_progress = (
            provider.status.progress.fraction or 0.0
            if provider.status.progress is not None
            else 0.0
        )
        self._provider_progress_visible = provider.status.progress is not None
        self._provider_local_size_text = _format_size(provider.status.local_size_bytes)
        self._provider_download_size_text = _format_optional_size(
            provider.status.download_size_bytes
        )
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(_PROVIDER_POLL_MS)
        self._poll_timer.timeout.connect(self.processPendingProviderEvents)
        self._poll_timer.start()

    @property
    def state_value(self) -> str:
        return self._state_str

    @property
    def error_message(self) -> str:
        return self._error_message

    @property
    def current_sentence_index(self) -> int:
        session = self._coordinator.session
        return session.current_sentence_index if session is not None else 0

    @property
    def can_play(self) -> bool:
        state = self._coordinator.state
        return self.provider_ready and state in {
            PlaybackState.IDLE,
            PlaybackState.PAUSED,
            PlaybackState.COMPLETED,
            PlaybackState.ERROR,
        }

    @property
    def provider_ready(self) -> bool:
        return self._provider.status.is_ready

    @Property(str, notify=stateChanged)
    def state(self) -> str:
        return self.state_value

    @Property(str, notify=errorMessageChanged)
    def errorMessage(self) -> str:
        return self.error_message

    @Property(int, notify=currentSentenceIndexChanged)
    def currentSentenceIndex(self) -> int:
        return self.current_sentence_index

    @Property(str, notify=currentSentenceTextChanged)
    def currentSentenceText(self) -> str:
        session = self._coordinator.session
        if session is None or not session.document.sentences:
            return ""
        index = session.current_sentence_index
        if 0 <= index < len(session.document.sentences):
            return session.document.sentences[index].text
        return ""

    @Property(int, notify=sentenceCountChanged)
    def sentenceCount(self) -> int:
        session = self._coordinator.session
        return len(session.document.sentences) if session is not None else 0

    @Property(float, notify=speedChanged)
    def speed(self) -> float:
        return self._speed

    @Property(bool, notify=canPlayChanged)
    def canPlay(self) -> bool:
        return self.can_play

    @Property(bool, notify=canPauseChanged)
    def canPause(self) -> bool:
        return self._coordinator.state == PlaybackState.PLAYING

    @Property(bool, notify=canStopChanged)
    def canStop(self) -> bool:
        return self._coordinator.state not in {PlaybackState.IDLE, PlaybackState.STOPPING}

    @Property(bool, notify=canPrevChanged)
    def canPrev(self) -> bool:
        session = self._coordinator.session
        return session is not None and session.current_sentence_index > 0

    @Property(bool, notify=canNextChanged)
    def canNext(self) -> bool:
        session = self._coordinator.session
        return session is not None and session.current_sentence_index + 1 < len(
            session.document.sentences
        )

    @Property(bool, notify=isPlayingChanged)
    def isPlaying(self) -> bool:
        return self._coordinator.state == PlaybackState.PLAYING

    @Property(str, notify=providerStateChanged)
    def providerState(self) -> str:
        return self._provider_state

    @Property(bool, notify=providerReadyChanged)
    def providerReady(self) -> bool:
        return self.provider_ready

    @Property(str, notify=providerStatusTextChanged)
    def providerStatusText(self) -> str:
        return self._provider_status_text

    @Property(float, notify=providerProgressChanged)
    def providerProgress(self) -> float:
        return self._provider_progress

    @Property(bool, notify=providerProgressVisibleChanged)
    def providerProgressVisible(self) -> bool:
        return self._provider_progress_visible

    @Property(str, notify=providerLocalSizeTextChanged)
    def providerLocalSizeText(self) -> str:
        return self._provider_local_size_text

    @Property(str, notify=providerDownloadSizeTextChanged)
    def providerDownloadSizeText(self) -> str:
        return self._provider_download_size_text

    @Property(list, notify=voiceOptionsChanged)
    def voiceOptions(self) -> list[str]:
        return [voice.display_name for voice in self._provider.available_voices()]

    @Property(int, notify=selectedVoiceIndexChanged)
    def selectedVoiceIndex(self) -> int:
        voice_id = self._provider.selection.voice_id
        for index, voice in enumerate(self._provider.available_voices()):
            if voice.voice_id == voice_id:
                return index
        return 0

    @Property(list, notify=qualityOptionsChanged)
    def qualityOptions(self) -> list[str]:
        return [option.display_name for option in self._provider.capabilities.quality_options]

    @Property(int, notify=selectedQualityIndexChanged)
    def selectedQualityIndex(self) -> int:
        selected = self._provider.selection.quality_profile
        for index, option in enumerate(self._provider.capabilities.quality_options):
            if option.profile == selected:
                return index
        return 0

    @Property(str, notify=providerSummaryChanged)
    def providerSummary(self) -> str:
        return (
            f"{self._provider.capabilities.identity.display_name} · "
            f"{self._provider.selection.voice_id} · "
            f"{quality_option_for_profile(self._provider.selection.quality_profile).display_name}"
        )

    @Slot(str)
    def loadText(self, text: str) -> None:
        previous_generation = self._active_generation_string()
        if previous_generation is not None:
            self._provider.cancel_generation(previous_generation)
        self._clear_ready_queue()
        self._current_result = None
        self._inflight_sentence_index = None
        self._defer_speed_boundary = False
        self._audio.stop()
        self._coordinator.load_text(text)
        self._next_request_index = 0
        self._set_error("")
        self._emit_all()

    @Slot()
    def beginCapture(self) -> None:
        self.stop()
        self._coordinator.begin_capture()
        self._emit_state()

    @Slot()
    def captureFailed(self) -> None:
        self._coordinator.capture_failed()
        self._emit_state()

    @Slot()
    def play(self) -> None:
        if not self.provider_ready:
            self._set_error(self._provider.status.actionable_error or self._provider_status_text)
            return
        session = self._coordinator.session
        if session is None or not session.document.sentences:
            return
        state = self._coordinator.state
        if state == PlaybackState.PAUSED:
            self._resume_from_pause()
            return
        if state == PlaybackState.ERROR:
            self._coordinator.reset_to_idle()
        if state == PlaybackState.COMPLETED:
            self._coordinator.seek_sentence(0)
        self._start_current_sentence_playback()

    @Slot()
    def pause(self) -> None:
        self._coordinator.pause()
        self._audio.pause()
        self._emit_state()

    @Slot()
    def stop(self) -> None:
        previous_generation = self._active_generation_string()
        if previous_generation is not None:
            self._provider.cancel_generation(previous_generation)
        self._clear_ready_queue()
        self._current_result = None
        self._inflight_sentence_index = None
        self._defer_speed_boundary = False
        self._audio.stop()
        if self._coordinator.state != PlaybackState.IDLE:
            self._coordinator.stop()
        self._emit_all()

    @Slot()
    def previousSentence(self) -> None:
        if not self._coordinator.previous_sentence():
            return
        self._handle_seek_or_voice_restart()

    @Slot()
    def nextSentence(self) -> None:
        if not self._coordinator.advance_sentence():
            return
        self._handle_seek_or_voice_restart()

    @Slot(float)
    def setSpeed(self, speed: float) -> None:
        if not math.isfinite(speed):
            self._set_error(f"Speed must be finite, got {speed!r}")
            return
        try:
            self._provider.set_speed(speed)
        except ProviderError as error:
            self._set_error(error.message)
            return
        self._speed = speed
        state = self._coordinator.state
        if (
            state in {PlaybackState.PLAYING, PlaybackState.PAUSED}
            and self._current_result is not None
        ):
            self._defer_speed_boundary = True
        elif state in {PlaybackState.PREPARING, PlaybackState.BUFFERING}:
            self._restart_current_sentence()
        self.speedChanged.emit(self._speed)

    @Slot(int)
    def selectVoiceIndex(self, index: int) -> None:
        voices = self._provider.available_voices()
        if not 0 <= index < len(voices):
            return
        try:
            self._provider.set_voice(voices[index].voice_id)
        except ProviderError as error:
            self._set_error(error.message)
            return
        self.selectedVoiceIndexChanged.emit(index)
        self.providerSummaryChanged.emit(self.providerSummary)
        self._handle_voice_or_quality_change()

    @Slot(int)
    def selectQualityIndex(self, index: int) -> None:
        options = self._provider.capabilities.quality_options
        if not 0 <= index < len(options):
            return
        try:
            self._provider.set_quality(options[index].profile)
        except ProviderError as error:
            self._set_error(error.message)
            return
        self.selectedQualityIndexChanged.emit(index)
        self.providerSummaryChanged.emit(self.providerSummary)
        self._handle_voice_or_quality_change()

    @Slot()
    def startProviderSetup(self) -> None:
        self._provider.start_setup(repair=False)
        self._sync_provider_state()

    @Slot()
    def cancelProviderSetup(self) -> None:
        self._provider.cancel_setup()

    @Slot()
    def repairProviderAssets(self) -> None:
        self._provider.start_setup(repair=True)
        self._sync_provider_state()

    @Slot()
    def removeProviderAssets(self) -> None:
        self.stop()
        self._provider.remove_assets()
        self._sync_provider_state()

    @Slot(str)
    def importCustomVoiceFromPath(self, path: str) -> None:
        if not path.strip():
            self._set_error("Choose a voice JSON file first.")
            return
        file_url = QUrl(path)
        local_path = file_url.toLocalFile() if file_url.isLocalFile() else path
        try:
            self._provider.import_custom_voice(Path(local_path))
        except ProviderError as error:
            self._set_error(error.message)
            return
        self.voiceOptionsChanged.emit()
        self.providerSummaryChanged.emit(self.providerSummary)
        self._set_error("")

    @Slot()
    def processPendingProviderEvents(self) -> None:
        if self._provider.status.is_ready:
            self._provider.ensure_worker_started()
        for event in self._provider.poll():
            self._process_provider_event(event)
        self._sync_provider_state()

    @Slot()
    def shutdown(self) -> None:
        self._poll_timer.stop()
        self.stop()
        self._provider.shutdown()

    def _start_current_sentence_playback(self) -> None:
        session = self._coordinator.session
        if session is None or not session.document.sentences:
            return
        self._clear_ready_queue()
        self._current_result = None
        self._inflight_sentence_index = None
        self._defer_speed_boundary = False
        if self._coordinator.state not in {PlaybackState.IDLE, PlaybackState.CAPTURING}:
            try:
                self._coordinator.stop()
            except RuntimeError:
                self._coordinator.reset_to_idle()
        self._coordinator.begin_preparing()
        self._coordinator.begin_buffering()
        self._next_request_index = session.current_sentence_index
        self._dispatch_if_possible()
        self._emit_all()

    def _resume_from_pause(self) -> None:
        self._coordinator.resume()
        if self._current_result is not None:
            self._audio.resume()
        elif self._ready_results:
            next_result = self._pop_ready_result(self.current_sentence_index)
            if next_result is not None:
                self._play_result(next_result)
        self._emit_state()

    def _handle_seek_or_voice_restart(self) -> None:
        state = self._coordinator.state
        if state in {
            PlaybackState.PREPARING,
            PlaybackState.BUFFERING,
            PlaybackState.PLAYING,
            PlaybackState.PAUSED,
        }:
            self._restart_current_sentence()
        else:
            self._emit_all()

    def _handle_voice_or_quality_change(self) -> None:
        state = self._coordinator.state
        if state in {
            PlaybackState.PREPARING,
            PlaybackState.BUFFERING,
            PlaybackState.PLAYING,
            PlaybackState.PAUSED,
        }:
            self._restart_current_sentence()

    def _restart_current_sentence(self) -> None:
        session = self._coordinator.session
        if session is None or not session.document.sentences:
            return
        previous_generation = self._active_generation_string()
        if previous_generation is not None:
            self._provider.cancel_generation(previous_generation)
        self._clear_ready_queue()
        self._current_result = None
        self._inflight_sentence_index = None
        self._defer_speed_boundary = False
        self._audio.stop()
        if self._coordinator.state != PlaybackState.IDLE:
            try:
                self._coordinator.stop()
            except RuntimeError:
                self._coordinator.reset_to_idle()
        self._start_current_sentence_playback()

    def _dispatch_if_possible(self) -> None:
        session = self._coordinator.session
        if session is None:
            return
        if self._inflight_sentence_index is not None:
            return
        if len(self._ready_results) >= _READY_QUEUE_LIMIT:
            return
        if self._ready_duration_seconds >= _READY_QUEUE_SECONDS_LIMIT:
            return
        if self._next_request_index >= len(session.document.sentences):
            return
        sentence = session.document.sentences[self._next_request_index]
        try:
            self._provider.submit_sentence(
                generation_id=str(session.generation_id),
                sentence_index=sentence.index,
                text=sentence.text,
            )
        except ProviderError as error:
            self._set_error(error.message)
            self._coordinator.mark_error()
            self._emit_state()
            return
        self._inflight_sentence_index = sentence.index
        self._next_request_index = sentence.index + 1

    def _process_provider_event(self, event: WorkerEvent) -> None:
        if isinstance(event, WorkerAudioEvent):
            self._handle_audio_event(event)
            return
        if isinstance(event, WorkerErrorEvent):
            if (
                event.generation_id is not None
                and event.generation_id != self._active_generation_string()
            ):
                return
            if event.code == "worker_crashed":
                self._clear_ready_queue()
                self._current_result = None
                self._inflight_sentence_index = None
            self._set_error(event.message)
            if self._coordinator.state not in {PlaybackState.IDLE, PlaybackState.CAPTURING}:
                self._coordinator.mark_error()
                self._emit_state()

    def _handle_audio_event(self, event: WorkerAudioEvent) -> None:
        generation_id = _uuid_from_string(event.generation_id)
        if not self._coordinator.is_valid_generation(generation_id):
            self._provider.release_audio(event.audio.name)
            return
        try:
            with open_shared_audio(event.audio) as lease:
                pcm_bytes = lease.read_bytes()
        except FileNotFoundError:
            self._set_error("The synthesized audio buffer was no longer available.")
            self._coordinator.mark_error()
            self._emit_state()
            return
        finally:
            self._provider.release_audio(event.audio.name)
        result = SynthesisResult(
            generation_id=generation_id,
            sentence_index=event.sentence_index,
            pcm_bytes=pcm_bytes,
            sample_rate=event.audio.sample_rate,
            channels=event.audio.channels,
        )
        self._inflight_sentence_index = None
        self._append_ready_result(result)
        if (
            self._coordinator.state == PlaybackState.BUFFERING
            and self.current_sentence_index == result.sentence_index
        ):
            next_result = self._pop_ready_result(result.sentence_index)
            if next_result is not None:
                self._coordinator.begin_playing()
                self._play_result(next_result)
                self._emit_state()
        self._dispatch_if_possible()

    def _play_result(self, result: SynthesisResult) -> None:
        self._current_result = result
        self._audio.play(result)

    def _on_audio_finished(self) -> None:
        if self._coordinator.state != PlaybackState.PLAYING:
            return
        self._current_result = None
        has_next = self._coordinator.advance_sentence()
        if not has_next:
            self._clear_ready_queue()
            self._coordinator.complete()
            self._emit_all()
            return
        if self._defer_speed_boundary:
            self._defer_speed_boundary = False
            self._restart_current_sentence()
            return
        next_index = self.current_sentence_index
        next_result = self._pop_ready_result(next_index)
        if next_result is not None:
            self._play_result(next_result)
            self._emit_all()
            self._dispatch_if_possible()
            return
        self._coordinator.begin_preparing()
        self._coordinator.begin_buffering()
        self._emit_all()
        self._dispatch_if_possible()

    def _on_audio_error(self, error: str) -> None:
        if self._coordinator.state in {PlaybackState.IDLE, PlaybackState.CAPTURING}:
            return
        self._set_error(error)
        self._current_result = None
        self._coordinator.mark_error()
        self._emit_state()

    def _append_ready_result(self, result: SynthesisResult) -> None:
        self._ready_results.append(result)
        self._ready_results.sort(key=lambda item: item.sentence_index)
        self._ready_duration_seconds = sum(item.duration_seconds for item in self._ready_results)

    def _pop_ready_result(self, sentence_index: int) -> SynthesisResult | None:
        for index, result in enumerate(self._ready_results):
            if result.sentence_index == sentence_index:
                removed = self._ready_results.pop(index)
                self._ready_duration_seconds = sum(
                    item.duration_seconds for item in self._ready_results
                )
                return removed
        return None

    def _clear_ready_queue(self) -> None:
        self._ready_results.clear()
        self._ready_duration_seconds = 0.0

    def _active_generation_string(self) -> str | None:
        session = self._coordinator.session
        return str(session.generation_id) if session is not None else None

    def _sync_provider_state(self) -> None:
        status = self._provider.status
        if status.state.value != self._provider_state:
            self._provider_state = status.state.value
            self.providerStateChanged.emit(self._provider_state)
            self.providerReadyChanged.emit(status.is_ready)
        progress = status.progress.fraction or 0.0 if status.progress is not None else 0.0
        if progress != self._provider_progress:
            self._provider_progress = progress
            self.providerProgressChanged.emit(progress)
        progress_visible = status.progress is not None
        if progress_visible != self._provider_progress_visible:
            self._provider_progress_visible = progress_visible
            self.providerProgressVisibleChanged.emit(progress_visible)
        provider_status_text = self._format_provider_status()
        if provider_status_text != self._provider_status_text:
            self._provider_status_text = provider_status_text
            self.providerStatusTextChanged.emit(provider_status_text)
        local_size = _format_size(status.local_size_bytes)
        if local_size != self._provider_local_size_text:
            self._provider_local_size_text = local_size
            self.providerLocalSizeTextChanged.emit(local_size)
        download_size = _format_optional_size(status.download_size_bytes)
        if download_size != self._provider_download_size_text:
            self._provider_download_size_text = download_size
            self.providerDownloadSizeTextChanged.emit(download_size)
        self.providerSummaryChanged.emit(self.providerSummary)
        self.canPlayChanged.emit(self.canPlay)

    def _format_provider_status(self) -> str:
        status = self._provider.status
        if status.state == ProviderSetupState.READY:
            return "Local speech ready."
        if status.state == ProviderSetupState.SETUP_REQUIRED:
            return "Download the local Supertonic model to enable speech."
        if status.state == ProviderSetupState.REPAIR_REQUIRED:
            return status.actionable_error or "Repair the local Supertonic assets."
        if status.state == ProviderSetupState.DOWNLOADING and status.progress is not None:
            item = status.progress.current_item or "model files"
            fraction = status.progress.fraction
            if fraction is None:
                return f"Downloading {item}…"
            return f"Downloading {item}… {fraction * 100:.0f}%"
        if status.state == ProviderSetupState.ERROR:
            return status.actionable_error or "Supertonic setup failed."
        return (
            status.message
            or status.actionable_error
            or status.state.value.replace("_", " ").title()
        )

    def _set_error(self, message: str) -> None:
        if message != self._error_message:
            self._error_message = message
            self.errorMessageChanged.emit(message)

    def _emit_state(self) -> None:
        new_state = self._coordinator.state.value
        if new_state != self._state_str:
            self._state_str = new_state
            self.stateChanged.emit(new_state)
        self.canPlayChanged.emit(self.can_play)
        self.canPauseChanged.emit(self.canPause)
        self.canStopChanged.emit(self.canStop)
        self.isPlayingChanged.emit(self.isPlaying)

    def _emit_all(self) -> None:
        self._emit_state()
        self.currentSentenceIndexChanged.emit(self.current_sentence_index)
        self.currentSentenceTextChanged.emit(self.currentSentenceText)
        self.sentenceCountChanged.emit(self.sentenceCount)
        self.canPrevChanged.emit(self.canPrev)
        self.canNextChanged.emit(self.canNext)
        self.selectedVoiceIndexChanged.emit(self.selectedVoiceIndex)
        self.selectedQualityIndexChanged.emit(self.selectedQualityIndex)
        self.providerSummaryChanged.emit(self.providerSummary)


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def _format_optional_size(size_bytes: int | None) -> str:
    return _format_size(size_bytes) if size_bytes is not None else "Unknown"


def _uuid_from_string(value: str) -> uuid.UUID:
    return uuid.UUID(value)
