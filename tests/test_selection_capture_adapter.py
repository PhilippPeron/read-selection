from __future__ import annotations

from PySide6.QtCore import QByteArray, QMimeData

from read_selection.infrastructure.selection_capture_adapter import _ClipboardSnapshot


def test_clipboard_snapshot_round_trips_all_materialized_formats() -> None:
    source = QMimeData()
    fixtures = {
        "text/plain": b"plain text",
        "text/html": b"<p>formatted</p>",
        "application/x-read-selection-test": bytes(range(32)),
    }
    for mime_type, value in fixtures.items():
        source.setData(mime_type, QByteArray(value))

    snapshot = _ClipboardSnapshot.from_mime_data(source)
    restored = snapshot.to_mime_data()

    assert set(restored.formats()) == set(fixtures)
    for mime_type, value in fixtures.items():
        assert bytes(restored.data(mime_type).data()) == value
