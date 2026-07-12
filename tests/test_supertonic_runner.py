from __future__ import annotations

from multiprocessing import queues
from typing import Any

from read_selection.domain.worker_protocol import InitializeWorkerCommand, command_from_payload
from read_selection.infrastructure.supertonic_runner import SupertonicWorkerRunner


class _FakeProcess:
    def __init__(self) -> None:
        self._alive = True
        self._exitcode: int | None = None

    @property
    def pid(self) -> int:
        return 123

    @property
    def exitcode(self) -> int | None:
        return self._exitcode

    def is_alive(self) -> bool:
        return self._alive

    def terminate(self) -> None:
        self._alive = False
        self._exitcode = -15

    def join(self, timeout: float | None = None) -> None:
        del timeout

    def crash(self, exitcode: int) -> None:
        self._alive = False
        self._exitcode = exitcode


class _FakeProcessFactory:
    def __init__(self) -> None:
        self.processes: list[_FakeProcess] = []
        self.command_queues: list[queues.Queue[dict[str, Any]]] = []
        self.event_queues: list[queues.Queue[dict[str, Any]]] = []

    def create(
        self,
        command_queue: queues.Queue[dict[str, Any]],
        event_queue: queues.Queue[dict[str, Any]],
    ) -> _FakeProcess:
        process = _FakeProcess()
        self.processes.append(process)
        self.command_queues.append(command_queue)
        self.event_queues.append(event_queue)
        return process


def test_unexpected_exit_restarts_with_fresh_queues_and_reinitializes() -> None:
    factory = _FakeProcessFactory()
    runner = SupertonicWorkerRunner(process_factory=factory, max_restarts=1)
    runner.initialize("model", "voices")
    first_command_queue = factory.command_queues[0]
    first_event_queue = factory.event_queues[0]

    assert command_from_payload(first_command_queue.get(timeout=1)) == InitializeWorkerCommand(
        "supertonic-3", "model", "voices"
    )

    factory.processes[0].crash(7)
    events = runner.poll_events()

    assert len(factory.processes) == 2
    assert factory.event_queues[1] is not first_event_queue
    assert command_from_payload(factory.command_queues[1].get(timeout=1)) == (
        InitializeWorkerCommand("supertonic-3", "model", "voices")
    )
    assert len(events) == 1
    assert events[0].code == "worker_crashed"  # type: ignore[union-attr]
    assert events[0].recoverable is True  # type: ignore[union-attr]

    factory.processes[1].crash(9)
    terminal_events = runner.poll_events()

    assert len(factory.processes) == 2
    assert len(terminal_events) == 1
    assert terminal_events[0].recoverable is False  # type: ignore[union-attr]


def test_crash_releases_outstanding_audio(monkeypatch: Any) -> None:
    released: list[str] = []
    monkeypatch.setattr(
        "read_selection.infrastructure.supertonic_runner.release_shared_memory_name",
        released.append,
    )
    factory = _FakeProcessFactory()
    runner = SupertonicWorkerRunner(process_factory=factory, max_restarts=0)
    runner.initialize("model", "voices")
    runner._outstanding_audio.update(("first", "second"))

    factory.processes[0].crash(1)
    runner.poll_events()

    assert sorted(released) == ["first", "second"]
    assert runner._outstanding_audio == set()
