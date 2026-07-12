from __future__ import annotations

import multiprocessing
from dataclasses import dataclass
from multiprocessing import queues
from queue import Empty
from typing import Any, Protocol

from ..domain.worker_protocol import (
    CancelGenerationCommand,
    InitializeWorkerCommand,
    ReleaseSharedMemoryCommand,
    ShutdownWorkerCommand,
    SynthesizeSentenceCommand,
    WorkerAudioEvent,
    WorkerCommand,
    WorkerErrorEvent,
    WorkerEvent,
    WorkerReadyEvent,
    command_to_payload,
    event_from_payload,
)
from .shared_audio import release_shared_memory_name
from .supertonic_assets import SUPERTONIC_MODEL_NAME
from .supertonic_worker import run_supertonic_worker


class WorkerProcess(Protocol):
    @property
    def pid(self) -> int | None: ...

    @property
    def exitcode(self) -> int | None: ...

    def is_alive(self) -> bool: ...
    def terminate(self) -> None: ...
    def join(self, timeout: float | None = None) -> None: ...


@dataclass(frozen=True)
class WorkerRuntimeInfo:
    sample_rate: int
    speed_min: float
    speed_max: float
    step_min: int
    step_max: int
    voice_ids: tuple[str, ...]
    language_codes: tuple[str, ...]


class WorkerProcessFactory(Protocol):
    def create(
        self,
        command_queue: queues.Queue[dict[str, Any]],
        event_queue: queues.Queue[dict[str, Any]],
    ) -> WorkerProcess: ...


class MultiprocessingWorkerProcessFactory:
    def __init__(self) -> None:
        self._context = multiprocessing.get_context("spawn")

    def create(
        self,
        command_queue: queues.Queue[dict[str, Any]],
        event_queue: queues.Queue[dict[str, Any]],
    ) -> WorkerProcess:
        process = self._context.Process(
            target=run_supertonic_worker,
            args=(command_queue, event_queue),
            name="read-selection-supertonic-worker",
        )
        process.start()
        return process


class SupertonicWorkerRunner:
    def __init__(
        self,
        process_factory: MultiprocessingWorkerProcessFactory | WorkerProcessFactory | None = None,
        max_restarts: int = 2,
    ) -> None:
        self._process_factory = process_factory or MultiprocessingWorkerProcessFactory()
        self._context = multiprocessing.get_context("spawn")
        self._command_queue: queues.Queue[dict[str, Any]] = self._context.Queue()
        self._event_queue: queues.Queue[dict[str, Any]] = self._context.Queue()
        self._process: WorkerProcess | None = None
        self._runtime_info: WorkerRuntimeInfo | None = None
        self._init_command: InitializeWorkerCommand | None = None
        self._max_restarts = max_restarts
        self._restart_count = 0
        self._should_run = False
        self._intentional_shutdown = False
        self._outstanding_audio: set[str] = set()

    @property
    def runtime_info(self) -> WorkerRuntimeInfo | None:
        return self._runtime_info

    @property
    def is_ready(self) -> bool:
        return (
            self._runtime_info is not None
            and self._process is not None
            and self._process.is_alive()
        )

    def initialize(self, model_dir: str, custom_voice_dir: str) -> None:
        self._init_command = InitializeWorkerCommand(
            model_name=SUPERTONIC_MODEL_NAME,
            model_dir=model_dir,
            custom_voice_dir=custom_voice_dir,
        )
        self._should_run = True
        self._intentional_shutdown = False
        self._runtime_info = None
        if self._process is None or not self._process.is_alive():
            self._spawn_process()
        self._send(self._init_command)

    def synthesize(self, command: SynthesizeSentenceCommand) -> None:
        self._send(command)

    def cancel_generation(self, generation_id: str) -> None:
        self._send(CancelGenerationCommand(generation_id))

    def release_audio(self, shared_memory_name: str) -> None:
        self._outstanding_audio.discard(shared_memory_name)
        if self._process is not None and self._process.is_alive():
            self._send(ReleaseSharedMemoryCommand(shared_memory_name))
        else:
            release_shared_memory_name(shared_memory_name)

    def shutdown(self) -> None:
        self._should_run = False
        self._intentional_shutdown = True
        self._runtime_info = None
        if self._process is not None and self._process.is_alive():
            self._send(ShutdownWorkerCommand())
            self._process.join(2.0)
        if self._process is not None and self._process.is_alive():
            self._process.terminate()
            self._process.join(2.0)
        self._process = None
        self._cleanup_outstanding_audio()

    def poll_events(self) -> list[WorkerEvent]:
        events: list[WorkerEvent] = []
        while True:
            try:
                payload = self._event_queue.get_nowait()
            except Empty:
                break
            event = event_from_payload(payload)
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
                self._restart_count = 0
            elif isinstance(event, WorkerAudioEvent):
                self._outstanding_audio.add(event.audio.name)
            events.append(event)

        crash_event = self._check_for_unexpected_exit()
        if crash_event is not None:
            events.append(crash_event)
        return events

    def _check_for_unexpected_exit(self) -> WorkerErrorEvent | None:
        if self._process is None or self._process.is_alive() or self._intentional_shutdown:
            return None
        exitcode = self._process.exitcode
        self._process = None
        self._runtime_info = None
        self._cleanup_outstanding_audio()
        if not self._should_run or self._init_command is None:
            return None
        if self._restart_count < self._max_restarts:
            self._restart_count += 1
            self._spawn_process()
            self._send(self._init_command)
            return WorkerErrorEvent(
                code="worker_crashed",
                message=(
                    f"Supertonic worker exited unexpectedly (exit code {exitcode}). "
                    f"Restarting {self._restart_count}/{self._max_restarts}."
                ),
                recoverable=True,
            )
        self._should_run = False
        return WorkerErrorEvent(
            code="worker_crashed",
            message=(
                f"Supertonic worker exited unexpectedly (exit code {exitcode}) and restart failed."
            ),
            recoverable=False,
        )

    def _spawn_process(self) -> None:
        self._command_queue = self._context.Queue()
        self._event_queue = self._context.Queue()
        self._process = self._process_factory.create(self._command_queue, self._event_queue)

    def _send(self, command: WorkerCommand) -> None:
        self._command_queue.put(command_to_payload(command))

    def _cleanup_outstanding_audio(self) -> None:
        for name in self._outstanding_audio:
            release_shared_memory_name(name)
        self._outstanding_audio.clear()
