from __future__ import annotations

import importlib.resources
import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject


def _load_tokens_text() -> str:
    """Load tokens.json: package resource first, source-tree fallback."""
    ref = importlib.resources.files("read_selection").joinpath("data/tokens.json")
    if ref.is_file():
        return ref.read_text(encoding="utf-8")
    fallback = Path(__file__).resolve().parents[3] / "design" / "tokens.json"
    return fallback.read_text(encoding="utf-8")


def load_tokens() -> dict[str, Any]:
    data = json.loads(_load_tokens_text())
    if not isinstance(data, dict):
        raise TypeError("tokens.json must contain a JSON object")
    return dict(data)


class ThemeViewModel(QObject):
    """Exposes design tokens to QML as constant properties.

    All values are sourced from design/tokens.json (package resource in wheel,
    source-tree fallback in development).
    """

    def __init__(
        self,
        tokens: dict[str, Any],
        reduced_motion: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        t = tokens
        self._radius_foreground: int = int(t["radius"]["foreground"])
        self._radius_icon: int = int(t["radius"]["icon"])
        self._radius_control: int = int(t["radius"]["control"])
        self._radius_card: int = int(t["radius"]["card"])
        self._size_pointer_target: int = int(t["size"]["pointerTarget"])
        self._size_compact_width: int = int(t["size"]["compactWidthDefault"])
        self._size_compact_height: int = int(t["size"]["compactHeight"])
        self._size_expanded_width: int = int(t["size"]["expandedWidthDefault"])
        self._size_expanded_height: int = int(t["size"]["expandedHeightDefault"])
        self._size_icon: int = int(t["size"]["icon"])
        self._spacing_xs: int = int(t["spacing"]["xs"])
        self._spacing_sm: int = int(t["spacing"]["sm"])
        self._spacing_md: int = int(t["spacing"]["md"])
        self._spacing_lg: int = int(t["spacing"]["lg"])
        self._spacing_xl: int = int(t["spacing"]["xl"])
        self._motion_feedback: int = int(t["motionMs"]["feedback"])
        self._motion_transition: int = int(t["motionMs"]["transition"])
        self._reduced_motion = reduced_motion
        self._typo_caption: int = int(t["typography"]["caption"]["pixelSize"])
        self._typo_body: int = int(t["typography"]["body"]["pixelSize"])
        self._typo_player_status: int = int(t["typography"]["playerStatus"]["pixelSize"])
        self._typo_section_title: int = int(t["typography"]["sectionTitle"]["pixelSize"])
        dark = t["dark"]
        self._color_overlay_dark: str = str(dark["overlay"])
        self._color_overlay_opaque_dark: str = str(dark["overlayOpaque"])
        self._color_overlay_border_dark: str = str(dark["overlayBorder"])
        self._color_overlay_highlight_dark: str = str(dark["overlayHighlight"])
        self._color_text_primary_dark: str = str(dark["textPrimary"])
        self._color_text_secondary_dark: str = str(dark["textSecondary"])
        self._color_accent_dark: str = str(dark["accent"])
        self._color_accent_hover_dark: str = str(dark["accentHover"])
        self._color_speaking_dark: str = str(dark["speaking"])
        light = t["light"]
        self._color_surface_light: str = str(light["surface"])
        self._color_surface_elevated_light: str = str(light["surfaceElevated"])
        self._color_selection_highlight_light: str = str(light["selectionHighlight"])
        self._color_border_light: str = str(light["overlayBorder"])
        self._color_text_primary_light: str = str(light["textPrimary"])
        self._color_text_secondary_light: str = str(light["textSecondary"])
        self._color_accent_light: str = str(light["accent"])
        self._color_error_light: str = str(light["error"])
        self._color_warning_light: str = str(light["warning"])
        self._color_warning_dark: str = str(dark["warning"])
        self._color_error_dark: str = str(dark["error"])

    @property
    def radius_foreground(self) -> int:
        return self._radius_foreground

    @property
    def radius_icon(self) -> int:
        return self._radius_icon

    @property
    def radius_control(self) -> int:
        return self._radius_control

    @property
    def size_pointer_target(self) -> int:
        return self._size_pointer_target

    @property
    def size_compact_width(self) -> int:
        return self._size_compact_width

    @property
    def size_compact_height(self) -> int:
        return self._size_compact_height

    @property
    def size_expanded_width(self) -> int:
        return self._size_expanded_width

    @property
    def size_expanded_height(self) -> int:
        return self._size_expanded_height

    @property
    def size_icon(self) -> int:
        return self._size_icon

    @property
    def motion_feedback(self) -> int:
        return self._motion_feedback

    @property
    def motion_transition(self) -> int:
        return self._motion_transition

    @property
    def reduced_motion(self) -> bool:
        return self._reduced_motion

    @property
    def color_overlay_dark(self) -> str:
        return self._color_overlay_dark

    @property
    def color_accent_dark(self) -> str:
        return self._color_accent_dark

    @property
    def color_text_primary_dark(self) -> str:
        return self._color_text_primary_dark

    @Property(int, constant=True)
    def radiusForeground(self) -> int:
        return self.radius_foreground

    @Property(int, constant=True)
    def radiusIcon(self) -> int:
        return self.radius_icon

    @Property(int, constant=True)
    def radiusControl(self) -> int:
        return self.radius_control

    @Property(int, constant=True)
    def radiusCard(self) -> int:
        return self._radius_card

    @Property(int, constant=True)
    def sizeCompactWidth(self) -> int:
        return self.size_compact_width

    @Property(int, constant=True)
    def sizePointerTarget(self) -> int:
        return self.size_pointer_target

    @Property(int, constant=True)
    def sizeCompactHeight(self) -> int:
        return self.size_compact_height

    @Property(int, constant=True)
    def sizeExpandedWidth(self) -> int:
        return self.size_expanded_width

    @Property(int, constant=True)
    def sizeExpandedHeight(self) -> int:
        return self.size_expanded_height

    @Property(int, constant=True)
    def sizeIcon(self) -> int:
        return self.size_icon

    @Property(int, constant=True)
    def spacingXs(self) -> int:
        return self._spacing_xs

    @Property(int, constant=True)
    def spacingSm(self) -> int:
        return self._spacing_sm

    @Property(int, constant=True)
    def spacingMd(self) -> int:
        return self._spacing_md

    @Property(int, constant=True)
    def spacingLg(self) -> int:
        return self._spacing_lg

    @Property(int, constant=True)
    def spacingXl(self) -> int:
        return self._spacing_xl

    @Property(int, constant=True)
    def motionMsFeedback(self) -> int:
        return self.motion_feedback

    @Property(int, constant=True)
    def motionMsTransition(self) -> int:
        return self.motion_transition

    @Property(bool, constant=True)
    def reducedMotion(self) -> bool:
        return self.reduced_motion

    @Property(int, constant=True)
    def typoCaption(self) -> int:
        return self._typo_caption

    @Property(int, constant=True)
    def typoBody(self) -> int:
        return self._typo_body

    @Property(int, constant=True)
    def typoPlayerStatus(self) -> int:
        return self._typo_player_status

    @Property(int, constant=True)
    def typoSectionTitle(self) -> int:
        return self._typo_section_title

    @Property(str, constant=True)
    def colorOverlayDark(self) -> str:
        return self.color_overlay_dark

    @Property(str, constant=True)
    def colorOverlayOpaqueDark(self) -> str:
        return self._color_overlay_opaque_dark

    @Property(str, constant=True)
    def colorOverlayBorderDark(self) -> str:
        return self._color_overlay_border_dark

    @Property(str, constant=True)
    def colorOverlayHighlightDark(self) -> str:
        return self._color_overlay_highlight_dark

    @Property(str, constant=True)
    def colorTextPrimaryDark(self) -> str:
        return self.color_text_primary_dark

    @Property(str, constant=True)
    def colorTextSecondaryDark(self) -> str:
        return self._color_text_secondary_dark

    @Property(str, constant=True)
    def colorAccentDark(self) -> str:
        return self.color_accent_dark

    @Property(str, constant=True)
    def colorAccentHoverDark(self) -> str:
        return self._color_accent_hover_dark

    @Property(str, constant=True)
    def colorSpeakingDark(self) -> str:
        return self._color_speaking_dark

    @Property(str, constant=True)
    def colorSurfaceLight(self) -> str:
        return self._color_surface_light

    @Property(str, constant=True)
    def colorSurfaceElevatedLight(self) -> str:
        return self._color_surface_elevated_light

    @Property(str, constant=True)
    def colorSelectionHighlightLight(self) -> str:
        return self._color_selection_highlight_light

    @Property(str, constant=True)
    def colorBorderLight(self) -> str:
        return self._color_border_light

    @Property(str, constant=True)
    def colorTextPrimaryLight(self) -> str:
        return self._color_text_primary_light

    @Property(str, constant=True)
    def colorTextSecondaryLight(self) -> str:
        return self._color_text_secondary_light

    @Property(str, constant=True)
    def colorAccentLight(self) -> str:
        return self._color_accent_light

    @Property(str, constant=True)
    def colorErrorLight(self) -> str:
        return self._color_error_light

    @Property(str, constant=True)
    def colorErrorDark(self) -> str:
        return self._color_error_dark

    @property
    def color_warning_light(self) -> str:
        return self._color_warning_light

    @property
    def color_warning_dark(self) -> str:
        return self._color_warning_dark

    @Property(str, constant=True)
    def colorWarningLight(self) -> str:
        return self.color_warning_light

    @Property(str, constant=True)
    def colorWarningDark(self) -> str:
        return self.color_warning_dark
