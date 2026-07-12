from __future__ import annotations

import re
from functools import partial
from pathlib import Path
from types import TracebackType

from PySide6.QtCore import QLockFile, QObject, QStandardPaths, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

_DEFAULT_INSTANCE_NAME = "read-selection"


def get_lock_file_path(instance_name: str = _DEFAULT_INSTANCE_NAME) -> Path:
    temp = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)
    safe_name = re.sub(r"[^a-zA-Z0-9_.-]", "-", instance_name)
    return Path(temp) / f"{safe_name}.lock"


class SingleInstanceError(RuntimeError):
    pass


class SingleInstanceGuard(QObject):
    """QLockFile + QLocalServer/QLocalSocket single-instance controller.

    The primary instance acquires the lock and listens for activation messages.
    A secondary instance sends "activate" to the primary and returns False from
    try_acquire(); the caller should then exit with code 0.
    """

    activation_requested = Signal()

    def __init__(
        self,
        instance_name: str = _DEFAULT_INSTANCE_NAME,
        lock_path: Path | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._instance_name = instance_name
        self._lock = QLockFile(str(lock_path or get_lock_file_path(instance_name)))
        self._lock.setStaleLockTime(0)
        self._server: QLocalServer | None = None
        self._connections: set[QLocalSocket] = set()

    def try_acquire(self) -> bool:
        """Attempt to become the primary instance.

        Returns True if this process is primary (lock acquired, IPC server started).
        Returns False if another instance holds the lock; sends it an activation
        message before returning.
        """
        if not self._lock.tryLock(100):
            self._notify_primary()
            return False
        QLocalServer.removeServer(self._instance_name)
        self._server = QLocalServer(self)
        if not self._server.listen(self._instance_name):
            message = self._server.errorString()
            self._server = None
            self._lock.unlock()
            raise SingleInstanceError(f"Unable to start activation server: {message}")
        self._server.newConnection.connect(self._handle_connection)
        return True

    def release(self) -> None:
        for connection in tuple(self._connections):
            connection.abort()
            connection.deleteLater()
        self._connections.clear()
        if self._server is not None:
            self._server.close()
            QLocalServer.removeServer(self._instance_name)
            self._server = None
        if self._lock.isLocked():
            self._lock.unlock()

    def _notify_primary(self) -> None:
        sock = QLocalSocket(self)
        sock.connectToServer(self._instance_name)
        if not sock.waitForConnected(1000):
            raise SingleInstanceError(
                f"Another instance owns the lock, but its activation server is unavailable: "
                f"{sock.errorString()}"
            )
        if sock.write(b"activate") < 0:
            raise SingleInstanceError(f"Unable to send an activation request: {sock.errorString()}")
        if sock.bytesToWrite() > 0 and not sock.waitForBytesWritten(500):
            raise SingleInstanceError(
                f"Unable to flush an activation request: {sock.errorString()}"
            )
        sock.disconnectFromServer()

    def _handle_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            if connection is None:
                return
            self._connections.add(connection)
            connection.readyRead.connect(partial(self._read_connection, connection))
            connection.disconnected.connect(partial(self._discard_connection, connection))
            if connection.bytesAvailable() > 0:
                self._read_connection(connection)

    def _read_connection(self, connection: QLocalSocket) -> None:
        data = bytes(connection.readAll().data()).strip()
        if data == b"activate":
            self.activation_requested.emit()
        connection.disconnectFromServer()

    def _discard_connection(self, connection: QLocalSocket) -> None:
        self._connections.discard(connection)
        connection.deleteLater()

    def __enter__(self) -> SingleInstanceGuard:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()
