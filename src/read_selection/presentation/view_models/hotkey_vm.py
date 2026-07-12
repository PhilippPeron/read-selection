from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...domain.models import HotkeyConflictReason, HotkeyRegistrationError, HotkeySpec
from ...domain.ports import HotkeyPort, SettingsPort

_CONFLICT_TR_KEYS: dict[HotkeyConflictReason, str] = {
    HotkeyConflictReason.ALREADY_REGISTERED: "settings.hotkey.conflict",
    HotkeyConflictReason.INVALID_COMBINATION: "settings.hotkey.invalid",
    HotkeyConflictReason.UNKNOWN: "settings.hotkey.error",
}


class HotkeyViewModel(QObject):
    """Exposes the persisted hotkey to QML and applies user-entered changes."""

    hotkeyTextChanged = Signal(str)
    statusMessageKeyChanged = Signal(str)

    def __init__(
        self,
        hotkey: HotkeyPort,
        settings: SettingsPort,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._hotkey = hotkey
        self._settings = settings
        self._spec = settings.get_hotkey_spec()
        self._status_key = ""

    @property
    def hotkey_text(self) -> str:
        return self._spec.to_text()

    @property
    def status_message_key(self) -> str:
        return self._status_key

    @Property(str, notify=hotkeyTextChanged)
    def hotkeyText(self) -> str:
        return self.hotkey_text

    @Property(str, notify=statusMessageKeyChanged)
    def statusMessageKey(self) -> str:
        return self.status_message_key

    def initial_register(self) -> HotkeyRegistrationError | None:
        """Register the persisted hotkey at startup; returns the error, if any."""
        try:
            self._hotkey.register(self._spec)
        except HotkeyRegistrationError as exc:
            self._set_status(_CONFLICT_TR_KEYS[exc.reason])
            return exc
        return None

    @Slot(str)
    def apply(self, text: str) -> None:
        try:
            spec = HotkeySpec.parse(text)
        except ValueError:
            self._set_status(_CONFLICT_TR_KEYS[HotkeyConflictReason.INVALID_COMBINATION])
            return

        try:
            self._hotkey.register(spec)
        except HotkeyRegistrationError as exc:
            self._set_status(_CONFLICT_TR_KEYS[exc.reason])
            return

        self._spec = spec
        self._settings.set_hotkey_spec(spec)
        self.hotkeyTextChanged.emit(self.hotkeyText)
        self._set_status("settings.hotkey.registered")

    def _set_status(self, key: str) -> None:
        self._status_key = key
        self.statusMessageKeyChanged.emit(key)
