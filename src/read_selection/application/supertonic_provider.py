from __future__ import annotations

import queue
import threading
from dataclasses import replace
from pathlib import Path

from ..domain.provider_models import (
    AUTO_LANGUAGE,
    SUPERTONIC_BUILTIN_VOICES,
    SUPERTONIC_DEFAULT_SAMPLE_RATE,
    SUPERTONIC_DEFAULT_SPEED,
    SUPERTONIC_DEFAULT_VOICE_ID,
    SUPERTONIC_QUALITY_OPTIONS,
    ProviderCapabilities,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    ProviderIdentity,
    ProviderKind,
    ProviderSelection,
    ProviderSetupState,
    ProviderSetupStatus,
    SupertonicQualityProfile,
    VoiceOption,
    quality_option_for_profile,
)
from ..domain.worker_protocol import (
    SynthesizeSentenceCommand,
    WorkerErrorEvent,
    WorkerEvent,
    WorkerReadyEvent,
)
from ..infrastructure.supertonic_assets import (
    DownloadCancellation,
    DownloadCancelledError,
    SupertonicAssetManager,
    validate_voice_file,
)
from ..infrastructure.supertonic_runner import SupertonicWorkerRunner, WorkerRuntimeInfo


class SupertonicProviderController:
    def __init__(
        self,
        asset_manager: SupertonicAssetManager,
        runner: SupertonicWorkerRunner,
        selection: ProviderSelection | None = None,
    ) -> None:
        self._asset_manager = asset_manager
        self._runner = runner
        self._status = asset_manager.refresh_status()
        self._selection = selection or ProviderSelection(voice_id=SUPERTONIC_DEFAULT_VOICE_ID)
        self._runtime_info: WorkerRuntimeInfo | None = None
        self._notices: queue.SimpleQueue[ProviderSetupStatus | ProviderError] = queue.SimpleQueue()
        self._download_cancellation: DownloadCancellation | None = None
        self._download_thread: threading.Thread | None = None
        self._worker_initializing = False
        self._provider_error_message = ""

    @property
    def status(self) -> ProviderSetupStatus:
        return self._status

    @property
    def provider_error_message(self) -> str:
        return self._provider_error_message

    @property
    def selection(self) -> ProviderSelection:
        return self._selection

    @property
    def capabilities(self) -> ProviderCapabilities:
        runtime = self._runtime_info
        speed_min = runtime.speed_min if runtime is not None else 0.7
        speed_max = runtime.speed_max if runtime is not None else 2.0
        sample_rate = runtime.sample_rate if runtime is not None else SUPERTONIC_DEFAULT_SAMPLE_RATE
        languages = runtime.language_codes if runtime is not None else ("en", "de", "na")
        return ProviderCapabilities(
            identity=ProviderIdentity(
                provider_id=ProviderId.SUPERTONIC,
                display_name="Supertonic",
                kind=ProviderKind.LOCAL,
                supports_custom_voice_import=True,
            ),
            supported_languages=(AUTO_LANGUAGE,) + tuple(languages),
            supports_auto_language=True,
            quality_options=SUPERTONIC_QUALITY_OPTIONS,
            speed_min=speed_min,
            speed_max=speed_max,
            default_speed=SUPERTONIC_DEFAULT_SPEED,
            default_voice_id=SUPERTONIC_DEFAULT_VOICE_ID,
            sample_rate=sample_rate,
        )

    def available_voices(self) -> tuple[VoiceOption, ...]:
        return SUPERTONIC_BUILTIN_VOICES + self._asset_manager.list_custom_voices()

    def set_voice(self, voice_id: str) -> None:
        available_ids = {voice.voice_id for voice in self.available_voices()}
        if voice_id not in available_ids:
            raise ProviderError(
                ProviderErrorCode.INVALID_VOICE,
                "That voice is not available.",
                recoverable=True,
            )
        self._selection = replace(self._selection, voice_id=voice_id)

    def set_quality(self, profile: SupertonicQualityProfile) -> None:
        option = quality_option_for_profile(profile)
        runtime = self._runtime_info
        if runtime is not None and not runtime.step_min <= option.total_steps <= runtime.step_max:
            raise ProviderError(
                ProviderErrorCode.INVALID_QUALITY,
                "That quality profile is not supported by the installed Supertonic SDK.",
                recoverable=True,
            )
        self._selection = replace(self._selection, quality_profile=profile)

    def set_speed(self, speed: float) -> None:
        limits = self.capabilities
        if speed < limits.speed_min or speed > limits.speed_max:
            raise ProviderError(
                ProviderErrorCode.INVALID_SPEED,
                f"Speed must stay between {limits.speed_min:.2f} and {limits.speed_max:.2f}.",
                recoverable=True,
            )
        self._selection = replace(self._selection, speed=speed)

    def ensure_worker_started(self) -> None:
        if not self._status.is_ready or self._runner.is_ready or self._worker_initializing:
            return
        self._worker_initializing = True
        self._status = replace(
            self._status,
            state=ProviderSetupState.INITIALIZING,
            message="Loading the local Supertonic model.",
            actionable_error="",
        )
        self._runner.initialize(
            model_dir=str(self._asset_manager.paths.model_dir),
            custom_voice_dir=str(self._asset_manager.paths.voices_dir),
        )

    def submit_sentence(self, generation_id: str, sentence_index: int, text: str) -> None:
        if self._status.state in {
            ProviderSetupState.SETUP_REQUIRED,
            ProviderSetupState.REPAIR_REQUIRED,
        }:
            raise ProviderError(
                ProviderErrorCode.SETUP_REQUIRED,
                "Supertonic setup is still required before playback can start.",
                recoverable=True,
            )
        if self._runtime_info is None or not self._runner.is_ready:
            raise ProviderError(
                ProviderErrorCode.WORKER_UNAVAILABLE,
                "Supertonic is still starting. Try again in a moment.",
                recoverable=True,
            )
        quality = quality_option_for_profile(self._selection.quality_profile)
        self._runner.synthesize(
            SynthesizeSentenceCommand(
                generation_id=generation_id,
                sentence_index=sentence_index,
                text=text,
                voice_id=self._selection.voice_id,
                total_steps=quality.total_steps,
                speed=self._selection.speed,
                lang=(
                    None if self._selection.language == AUTO_LANGUAGE else self._selection.language
                ),
            )
        )

    def cancel_generation(self, generation_id: str) -> None:
        self._runner.cancel_generation(generation_id)

    def release_audio(self, shared_memory_name: str) -> None:
        self._runner.release_audio(shared_memory_name)

    def poll(self) -> list[WorkerEvent]:
        self._drain_notices()
        events = self._runner.poll_events()
        for event in events:
            if isinstance(event, WorkerReadyEvent):
                self._runtime_info = WorkerRuntimeInfo(
                    sample_rate=event.sample_rate,
                    speed_min=event.speed_min,
                    speed_max=event.speed_max,
                    step_min=event.step_min,
                    step_max=event.step_max,
                    voice_ids=event.voice_ids,
                    language_codes=event.language_codes,
                )
                self._worker_initializing = False
                self._provider_error_message = ""
                self._status = replace(
                    self._status,
                    state=ProviderSetupState.READY,
                    progress=None,
                    message="Local speech is ready.",
                    actionable_error="",
                )
            elif isinstance(event, WorkerErrorEvent):
                self._provider_error_message = event.message
                if event.code in {
                    "initialization_failed",
                    "worker_crashed",
                }:
                    self._worker_initializing = event.recoverable and event.code == "worker_crashed"
                    self._runtime_info = None
                    self._status = replace(
                        self._status,
                        state=ProviderSetupState.INITIALIZING
                        if self._worker_initializing
                        else ProviderSetupState.ERROR,
                        message=event.message if self._worker_initializing else "",
                        actionable_error="" if self._worker_initializing else event.message,
                    )
        return events

    def start_setup(self, *, repair: bool = False) -> None:
        if self._download_thread is not None and self._download_thread.is_alive():
            return
        self._runner.shutdown()
        self._runtime_info = None
        self._worker_initializing = False
        self._download_cancellation = DownloadCancellation()
        state = ProviderSetupState.VALIDATING if repair else ProviderSetupState.DOWNLOADING
        self._status = replace(
            self._status,
            state=state,
            progress=None,
            actionable_error="",
            message="",
        )
        self._download_thread = threading.Thread(
            target=self._run_download,
            args=(self._download_cancellation,),
            daemon=True,
        )
        self._download_thread.start()

    def cancel_setup(self) -> None:
        if self._download_cancellation is not None:
            self._download_cancellation.cancel()

    def remove_assets(self) -> None:
        if self._download_cancellation is not None:
            self._download_cancellation.cancel()
        self._runner.shutdown()
        self._runtime_info = None
        self._worker_initializing = False
        self._asset_manager.remove_assets()
        self._status = self._asset_manager.refresh_status()

    def import_custom_voice(self, source_path: Path) -> None:
        self._asset_manager.import_custom_voice(source_path)

    def validate_custom_voice_path(self, source_path: Path) -> str | None:
        return validate_voice_file(source_path)

    def shutdown(self) -> None:
        if self._download_cancellation is not None:
            self._download_cancellation.cancel()
        self._runner.shutdown()

    def _run_download(self, cancellation: DownloadCancellation) -> None:
        try:
            self._asset_manager.download_or_repair(
                cancellation=cancellation,
                progress=lambda progress: self._notices.put(
                    ProviderSetupStatus(
                        state=ProviderSetupState.DOWNLOADING,
                        local_size_bytes=self._asset_manager.local_model_size_bytes(),
                        download_size_bytes=progress.total_bytes,
                        progress=progress,
                    )
                ),
            )
            self._notices.put(self._asset_manager.refresh_status())
        except DownloadCancelledError:
            self._notices.put(
                ProviderSetupStatus(
                    state=ProviderSetupState.SETUP_REQUIRED,
                    local_size_bytes=self._asset_manager.local_model_size_bytes(),
                    download_size_bytes=self._asset_manager.discover_download_size_bytes(),
                    actionable_error="Model download cancelled.",
                )
            )
        except ProviderError as error:
            self._notices.put(error)
        except Exception as error:
            self._notices.put(
                ProviderError(
                    ProviderErrorCode.DOWNLOAD_FAILED,
                    f"Model download failed: {type(error).__name__}",
                    recoverable=True,
                )
            )

    def _drain_notices(self) -> None:
        while True:
            try:
                notice = self._notices.get_nowait()
            except queue.Empty:
                break
            if isinstance(notice, ProviderSetupStatus):
                self._status = notice
            else:
                self._provider_error_message = notice.message
                self._status = ProviderSetupStatus(
                    state=ProviderSetupState.ERROR,
                    local_size_bytes=self._asset_manager.local_model_size_bytes(),
                    download_size_bytes=self._asset_manager.discover_download_size_bytes(),
                    actionable_error=notice.message,
                )
