from __future__ import annotations

from pathlib import Path
from typing import cast

from read_selection.application.supertonic_provider import SupertonicProviderController
from read_selection.domain.provider_models import (
    ProviderSetupState,
    ProviderSetupStatus,
    VoiceOption,
)
from read_selection.domain.worker_protocol import WorkerErrorEvent, WorkerEvent, WorkerReadyEvent
from read_selection.infrastructure.supertonic_assets import SupertonicAssetManager, SupertonicPaths
from read_selection.infrastructure.supertonic_runner import SupertonicWorkerRunner


class _ReadyAssetManager:
    def __init__(self, root: Path) -> None:
        self.paths = SupertonicPaths(root)

    def refresh_status(self) -> ProviderSetupStatus:
        return ProviderSetupStatus(ProviderSetupState.READY, 100, 100)

    def list_custom_voices(self) -> tuple[VoiceOption, ...]:
        return ()


class _ControlledRunner:
    def __init__(self) -> None:
        self.is_ready = False
        self.initialize_calls: list[tuple[str, str]] = []
        self.events: list[WorkerEvent] = []

    def initialize(self, model_dir: str, custom_voice_dir: str) -> None:
        self.initialize_calls.append((model_dir, custom_voice_dir))

    def poll_events(self) -> list[WorkerEvent]:
        events, self.events = self.events, []
        return events


def _controller(tmp_path: Path) -> tuple[SupertonicProviderController, _ControlledRunner]:
    assets = _ReadyAssetManager(tmp_path)
    runner = _ControlledRunner()
    controller = SupertonicProviderController(
        cast(SupertonicAssetManager, assets),
        cast(SupertonicWorkerRunner, runner),
    )
    return controller, runner


def test_worker_initialization_transitions_to_ready(tmp_path: Path) -> None:
    controller, runner = _controller(tmp_path)

    controller.ensure_worker_started()

    assert controller.status.state.value == ProviderSetupState.INITIALIZING.value
    assert len(runner.initialize_calls) == 1

    runner.is_ready = True
    runner.events.append(WorkerReadyEvent(44_100, 0.7, 2.0, 1, 32, ("M1",), ("en", "de", "na")))
    controller.poll()

    assert controller.status.state == ProviderSetupState.READY
    assert controller.status.message == "Local speech is ready."
    assert controller.capabilities.speed_min == 0.7


def test_recoverable_worker_crash_returns_to_initializing(tmp_path: Path) -> None:
    controller, runner = _controller(tmp_path)
    controller.ensure_worker_started()
    runner.events.append(WorkerErrorEvent("worker_crashed", "Restarting.", recoverable=True))

    controller.poll()

    assert controller.status.state == ProviderSetupState.INITIALIZING
    assert controller.status.message == "Restarting."
    assert controller.provider_error_message == "Restarting."


def test_terminal_initialization_failure_moves_to_error(tmp_path: Path) -> None:
    controller, runner = _controller(tmp_path)
    controller.ensure_worker_started()
    runner.events.append(
        WorkerErrorEvent("initialization_failed", "Model failed.", recoverable=False)
    )

    controller.poll()

    assert controller.status.state == ProviderSetupState.ERROR
    assert controller.status.actionable_error == "Model failed."
