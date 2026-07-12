from __future__ import annotations

import enum
import math
import uuid
from dataclasses import dataclass, field
from typing import Final

SELECTION_MAX_CHARS: Final[int] = 100_000


class PlaybackState(enum.Enum):
    IDLE = "idle"
    CAPTURING = "capturing"
    PREPARING = "preparing"
    BUFFERING = "buffering"
    PLAYING = "playing"
    PAUSED = "paused"
    STOPPING = "stopping"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass(frozen=True)
class Sentence:
    index: int
    text: str


@dataclass(frozen=True)
class TextDocument:
    sentences: tuple[Sentence, ...]
    raw_text: str


@dataclass
class PlaybackSession:
    generation_id: uuid.UUID
    document: TextDocument
    current_sentence_index: int = 0
    speed: float = 1.0


@dataclass(frozen=True)
class SynthesisResult:
    generation_id: uuid.UUID
    sentence_index: int
    pcm_bytes: bytes
    sample_rate: int
    channels: int

    @property
    def frame_count(self) -> int:
        return len(self.pcm_bytes) // max(1, self.channels * 4)

    @property
    def duration_seconds(self) -> float:
        if self.sample_rate <= 0:
            return 0.0
        return self.frame_count / self.sample_rate


@dataclass(frozen=True)
class SynthesisFailure:
    generation_id: uuid.UUID
    sentence_index: int
    message: str


@dataclass(frozen=True)
class SynthesisRequest:
    text: str
    generation_id: uuid.UUID
    sentence_index: int
    speed: float = 1.0
    voice_id: str = "M1"
    total_steps: int = 8
    lang: str | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.speed) or not 0.5 <= self.speed <= 3.0:
            raise ValueError(f"speed must be 0.5-3.0, got {self.speed}")
        if not self.voice_id.strip():
            raise ValueError("voice_id must not be empty")
        if self.total_steps <= 0:
            raise ValueError(f"total_steps must be positive, got {self.total_steps}")


class SynthesisError(Exception):
    """Raised by a TTS provider when synthesis fails."""


class OverlayMode(enum.Enum):
    EXPANDED = "expanded"
    COMPACT = "compact"
    ICON = "icon"


class CaptureMethod(enum.Enum):
    UIA = "uia"
    CLIPBOARD = "clipboard"


class CaptureFailureReason(enum.Enum):
    EMPTY_SELECTION = "empty_selection"
    PROTECTED_APPLICATION = "protected_application"
    NO_FOCUSED_CONTROL = "no_focused_control"
    CLIPBOARD_TIMEOUT = "clipboard_timeout"
    CLIPBOARD_UNAVAILABLE = "clipboard_unavailable"
    CLIPBOARD_RESTORE_FAILED = "clipboard_restore_failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class SelectionCapture:
    method: CaptureMethod
    text: str
    control_type: str = ""
    control_class: str = ""
    elapsed_ms: float = 0.0
    clipboard_restored: bool | None = None


class SelectionCaptureError(Exception):
    """Raised by a capture port when no usable selection could be retrieved.

    This must never be silently swallowed: callers use ``reason`` to produce an
    actionable, localized message instead of claiming success.
    """

    def __init__(
        self,
        reason: CaptureFailureReason,
        message: str,
        *,
        elapsed_ms: float = 0.0,
        clipboard_restored: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.elapsed_ms = elapsed_ms
        self.clipboard_restored = clipboard_restored


class SelectionTooLargeError(Exception):
    """Raised when a captured selection exceeds SELECTION_MAX_CHARS."""

    def __init__(self, actual_length: int, max_chars: int) -> None:
        super().__init__(f"Selection has {actual_length} characters; the limit is {max_chars}.")
        self.actual_length = actual_length
        self.max_chars = max_chars


class HotkeyModifier(enum.Flag):
    NONE = 0
    ALT = enum.auto()
    CONTROL = enum.auto()
    SHIFT = enum.auto()
    WIN = enum.auto()


_MODIFIER_NAMES: dict[str, HotkeyModifier] = {
    "ctrl": HotkeyModifier.CONTROL,
    "control": HotkeyModifier.CONTROL,
    "alt": HotkeyModifier.ALT,
    "shift": HotkeyModifier.SHIFT,
    "win": HotkeyModifier.WIN,
    "windows": HotkeyModifier.WIN,
    "meta": HotkeyModifier.WIN,
}

_MODIFIER_DISPLAY_ORDER: tuple[tuple[HotkeyModifier, str], ...] = (
    (HotkeyModifier.CONTROL, "Ctrl"),
    (HotkeyModifier.ALT, "Alt"),
    (HotkeyModifier.SHIFT, "Shift"),
    (HotkeyModifier.WIN, "Win"),
)


@dataclass(frozen=True)
class HotkeySpec:
    """A portable description of a global hotkey; Win32 codes live in infrastructure."""

    modifiers: HotkeyModifier
    key: str

    def __post_init__(self) -> None:
        if not self.key or not self.key.strip():
            raise ValueError("HotkeySpec.key must not be empty")
        object.__setattr__(self, "key", self.key.strip().upper())
        if self.modifiers == HotkeyModifier.NONE:
            raise ValueError("HotkeySpec requires at least one modifier")

    @staticmethod
    def default() -> HotkeySpec:
        return HotkeySpec(modifiers=HotkeyModifier.CONTROL | HotkeyModifier.ALT, key="SPACE")

    def to_text(self) -> str:
        parts = [name for mod, name in _MODIFIER_DISPLAY_ORDER if mod in self.modifiers]
        parts.append(self.key.title() if len(self.key) > 1 else self.key)
        return "+".join(parts)

    @staticmethod
    def parse(text: str) -> HotkeySpec:
        tokens = [token.strip() for token in text.split("+") if token.strip()]
        if not tokens:
            raise ValueError(f"Invalid hotkey text: {text!r}")
        modifiers = HotkeyModifier.NONE
        key: str | None = None
        for token in tokens:
            lowered = token.lower()
            if lowered in _MODIFIER_NAMES:
                modifiers |= _MODIFIER_NAMES[lowered]
                continue
            if key is not None:
                raise ValueError(f"Invalid hotkey text: multiple keys in {text!r}")
            key = token
        if key is None:
            raise ValueError(f"Invalid hotkey text: no key specified in {text!r}")
        return HotkeySpec(modifiers=modifiers, key=key)


class HotkeyConflictReason(enum.Enum):
    ALREADY_REGISTERED = "already_registered"
    INVALID_COMBINATION = "invalid_combination"
    UNKNOWN = "unknown"


class HotkeyRegistrationError(Exception):
    """Raised by a hotkey port when Win32 RegisterHotKey fails."""

    def __init__(
        self,
        spec: HotkeySpec,
        reason: HotkeyConflictReason,
        win32_error: int | None = None,
    ) -> None:
        super().__init__(
            f"Unable to register hotkey {spec.to_text()!r} ({reason.value}, "
            f"win32_error={win32_error})"
        )
        self.spec = spec
        self.reason = reason
        self.win32_error = win32_error


@dataclass(frozen=True)
class SourceSpan:
    """Maps a half-open normalized-text range back to a half-open source-text range."""

    normalized_start: int
    normalized_end: int
    source_start: int
    source_end: int


@dataclass(frozen=True)
class NormalizedDocument:
    text: str
    raw_text: str
    is_markdown: bool
    spans: tuple[SourceSpan, ...]

    def map_to_source(self, normalized_index: int) -> int | None:
        """Return the source offset for a normalized offset, or None if unmapped."""
        for span in self.spans:
            if span.normalized_start <= normalized_index < span.normalized_end:
                return span.source_start + (normalized_index - span.normalized_start)
        return None


@dataclass(frozen=True)
class DiagnosticEvent:
    """A redaction-safe diagnostic record: context values must never contain selected text."""

    code: str
    message: str
    context: dict[str, str] = field(default_factory=dict)
