from __future__ import annotations

import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent

import pytest
from PySide6.QtCore import QCoreApplication

from read_selection.infrastructure.single_instance import SingleInstanceGuard


@pytest.fixture(autouse=True)
def qt_app() -> Iterator[QCoreApplication]:
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


def test_secondary_instance_notifies_primary(
    tmp_path: Path,
) -> None:
    instance_name = f"ReadSelectionTest-{uuid.uuid4().hex}"
    lock_path = tmp_path / "instance.lock"
    ready_path = tmp_path / "ready"
    secondary = SingleInstanceGuard(instance_name=instance_name, lock_path=lock_path)
    script = dedent(
        f"""
        import sys
        from pathlib import Path
        from PySide6.QtCore import QCoreApplication, QTimer
        from read_selection.infrastructure.single_instance import SingleInstanceGuard

        app = QCoreApplication([])
        guard = SingleInstanceGuard(
            instance_name={instance_name!r},
            lock_path=Path({str(lock_path)!r}),
        )
        if not guard.try_acquire():
            raise SystemExit(3)
        guard.activation_requested.connect(app.quit)
        Path({str(ready_path)!r}).write_text("ready", encoding="utf-8")
        QTimer.singleShot(5000, lambda: app.exit(4))
        exit_code = app.exec()
        guard.release()
        raise SystemExit(exit_code)
        """
    )
    primary = subprocess.Popen([sys.executable, "-c", script])
    try:
        deadline = time.monotonic() + 3
        while not ready_path.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready_path.exists(), "Primary IPC process did not become ready"

        assert secondary.try_acquire() is False
        assert primary.wait(timeout=3) == 0
    finally:
        secondary.release()
        if primary.poll() is None:
            primary.terminate()
            primary.wait(timeout=3)
