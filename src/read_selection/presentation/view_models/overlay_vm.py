from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...domain.models import OverlayMode
from ...domain.ports import SettingsPort


class OverlayViewModel(QObject):
    displayModeChanged = Signal(str)
    overlayVisibleChanged = Signal(bool)
    hasTrayChanged = Signal(bool)
    mainWindowVisibleChanged = Signal(bool)

    def __init__(self, settings: SettingsPort, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._mode = settings.get_overlay_mode()
        self._visible = True
        self._has_tray = False
        self._main_window_visible = settings.get_main_window_visible()

    @property
    def display_mode(self) -> str:
        return self._mode.value

    @property
    def overlay_visible(self) -> bool:
        return self._visible

    @property
    def main_window_visible(self) -> bool:
        return self._main_window_visible

    @Property(str, notify=displayModeChanged)
    def displayMode(self) -> str:
        return self.display_mode

    @Property(bool, notify=overlayVisibleChanged)
    def overlayVisible(self) -> bool:
        return self.overlay_visible

    @Property(bool, notify=hasTrayChanged)
    def hasTray(self) -> bool:
        return self._has_tray

    @Property(bool, notify=mainWindowVisibleChanged)
    def mainWindowVisible(self) -> bool:
        return self.main_window_visible

    @Slot(str)
    def setDisplayMode(self, mode: str) -> None:
        try:
            new_mode = OverlayMode(mode)
        except ValueError:
            return
        self.setOverlayVisible(True)
        if new_mode != self._mode:
            self._mode = new_mode
            self._settings.set_overlay_mode(new_mode)
            self.displayModeChanged.emit(self._mode.value)

    @Slot(bool)
    def setOverlayVisible(self, visible: bool) -> None:
        if visible != self._visible:
            self._visible = visible
            self.overlayVisibleChanged.emit(visible)

    @Slot(bool)
    def setHasTray(self, value: bool) -> None:
        if value != self._has_tray:
            self._has_tray = value
            self.hasTrayChanged.emit(value)

    @Slot(bool)
    def setMainWindowVisible(self, visible: bool) -> None:
        if visible == self._main_window_visible:
            return
        self._main_window_visible = visible
        self._settings.set_main_window_visible(visible)
        self.mainWindowVisibleChanged.emit(visible)
