from __future__ import annotations

import math

from PySide6.QtCore import QSettings

from ..domain.models import HotkeySpec, OverlayMode
from ..domain.provider_models import (
    SUPERTONIC_DEFAULT_SPEED,
    SUPERTONIC_DEFAULT_VOICE_ID,
    SupertonicQualityProfile,
)


class SettingsAdapter:
    """Persists non-sensitive UI preferences via QSettings."""

    def __init__(self, scope: str = "read_selection") -> None:
        self._settings = QSettings("ReadSelection", scope)

    def clear(self) -> None:
        self._settings.clear()

    def get_language(self) -> str:
        return str(self._settings.value("language", "en"))

    def set_language(self, lang: str) -> None:
        self._settings.setValue("language", lang)

    def get_overlay_mode(self) -> OverlayMode:
        value = str(self._settings.value("overlay_mode", OverlayMode.COMPACT.value))
        try:
            return OverlayMode(value)
        except ValueError:
            return OverlayMode.COMPACT

    def set_overlay_mode(self, mode: OverlayMode) -> None:
        self._settings.setValue("overlay_mode", mode.value)

    def get_main_window_visible(self) -> bool:
        value = self._settings.value("main_window_visible", True)
        if isinstance(value, str):
            return value.lower() in {"true", "1"}
        return bool(value)

    def set_main_window_visible(self, visible: bool) -> None:
        self._settings.setValue("main_window_visible", visible)

    def get_hotkey_spec(self) -> HotkeySpec:
        value = self._settings.value("hotkey_spec", "")
        text = str(value) if value else ""
        if not text:
            return HotkeySpec.default()
        try:
            return HotkeySpec.parse(text)
        except ValueError:
            return HotkeySpec.default()

    def set_hotkey_spec(self, spec: HotkeySpec) -> None:
        self._settings.setValue("hotkey_spec", spec.to_text())

    def get_supertonic_voice_id(self) -> str:
        value = self._settings.value("supertonic_voice_id", SUPERTONIC_DEFAULT_VOICE_ID)
        text = str(value) if value else SUPERTONIC_DEFAULT_VOICE_ID
        return text or SUPERTONIC_DEFAULT_VOICE_ID

    def set_supertonic_voice_id(self, voice_id: str) -> None:
        self._settings.setValue("supertonic_voice_id", voice_id)

    def get_supertonic_quality(self) -> SupertonicQualityProfile:
        value = str(
            self._settings.value(
                "supertonic_quality",
                SupertonicQualityProfile.BALANCED.value,
            )
        )
        try:
            return SupertonicQualityProfile(value)
        except ValueError:
            return SupertonicQualityProfile.BALANCED

    def set_supertonic_quality(self, profile: SupertonicQualityProfile) -> None:
        self._settings.setValue("supertonic_quality", profile.value)

    def get_supertonic_speed(self) -> float:
        value = self._settings.value("supertonic_speed", SUPERTONIC_DEFAULT_SPEED)
        if not isinstance(value, str | int | float):
            return SUPERTONIC_DEFAULT_SPEED
        try:
            speed = float(value)
        except (TypeError, ValueError):
            return SUPERTONIC_DEFAULT_SPEED
        if not math.isfinite(speed) or not 0.7 <= speed <= 2.0:
            return SUPERTONIC_DEFAULT_SPEED
        return speed

    def set_supertonic_speed(self, speed: float) -> None:
        self._settings.setValue("supertonic_speed", speed)
