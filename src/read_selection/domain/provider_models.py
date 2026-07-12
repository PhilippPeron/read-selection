from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

AUTO_LANGUAGE = "auto"
SUPERTONIC_DEFAULT_SPEED = 1.05
SUPERTONIC_DEFAULT_VOICE_ID = "M1"
SUPERTONIC_DEFAULT_SAMPLE_RATE = 44_100


class ProviderKind(enum.Enum):
    LOCAL = "local"
    CLOUD = "cloud"


class ProviderId(enum.Enum):
    SUPERTONIC = "supertonic_local"


class ProviderSetupState(enum.Enum):
    SETUP_REQUIRED = "setup_required"
    DOWNLOADING = "downloading"
    VALIDATING = "validating"
    INITIALIZING = "initializing"
    REPAIR_REQUIRED = "repair_required"
    READY = "ready"
    REMOVING = "removing"
    ERROR = "error"


class VoiceKind(enum.Enum):
    BUILTIN = "builtin"
    CUSTOM = "custom"


class ProviderErrorCode(enum.Enum):
    SETUP_REQUIRED = "setup_required"
    SETUP_FAILED = "setup_failed"
    DOWNLOAD_FAILED = "download_failed"
    VALIDATION_FAILED = "validation_failed"
    CANCELLED = "cancelled"
    INVALID_SPEED = "invalid_speed"
    INVALID_QUALITY = "invalid_quality"
    INVALID_VOICE = "invalid_voice"
    SYNTHESIS_FAILED = "synthesis_failed"
    WORKER_CRASHED = "worker_crashed"
    WORKER_UNAVAILABLE = "worker_unavailable"
    INTERNAL = "internal"


class SupertonicQualityProfile(enum.Enum):
    FAST = "fast"
    BALANCED = "balanced"
    HIGH = "high"


@dataclass(frozen=True)
class SupertonicQualityOption:
    profile: SupertonicQualityProfile
    display_name: str
    total_steps: int


SUPERTONIC_QUALITY_OPTIONS: tuple[SupertonicQualityOption, ...] = (
    SupertonicQualityOption(
        profile=SupertonicQualityProfile.FAST,
        display_name="Fast",
        total_steps=4,
    ),
    SupertonicQualityOption(
        profile=SupertonicQualityProfile.BALANCED,
        display_name="Balanced",
        total_steps=8,
    ),
    SupertonicQualityOption(
        profile=SupertonicQualityProfile.HIGH,
        display_name="High",
        total_steps=16,
    ),
)


@dataclass(frozen=True)
class VoiceOption:
    voice_id: str
    display_name: str
    kind: VoiceKind
    source_path: Path | None = None


SUPERTONIC_BUILTIN_VOICES: tuple[VoiceOption, ...] = tuple(
    VoiceOption(voice_id=voice_id, display_name=voice_id, kind=VoiceKind.BUILTIN)
    for voice_id in ("M1", "M2", "M3", "M4", "M5", "F1", "F2", "F3", "F4", "F5")
)


@dataclass(frozen=True)
class ProviderIdentity:
    provider_id: ProviderId
    display_name: str
    kind: ProviderKind
    supports_custom_voice_import: bool


@dataclass(frozen=True)
class ProviderCapabilities:
    identity: ProviderIdentity
    supported_languages: tuple[str, ...]
    supports_auto_language: bool
    quality_options: tuple[SupertonicQualityOption, ...]
    speed_min: float
    speed_max: float
    default_speed: float
    default_voice_id: str
    sample_rate: int

    def __post_init__(self) -> None:
        if not 0 < self.speed_min <= self.default_speed <= self.speed_max:
            raise ValueError("Provider speed limits must include the default speed.")
        if self.sample_rate <= 0:
            raise ValueError("Provider sample rate must be positive.")
        if not self.quality_options:
            raise ValueError("Provider must expose at least one quality option.")


@dataclass(frozen=True)
class DownloadProgress:
    phase: str
    completed_files: int
    total_files: int | None
    completed_bytes: int
    total_bytes: int | None
    current_item: str = ""

    @property
    def fraction(self) -> float | None:
        if self.total_bytes is not None and self.total_bytes > 0:
            return min(1.0, max(0.0, self.completed_bytes / self.total_bytes))
        if self.total_files is not None and self.total_files > 0:
            return min(1.0, max(0.0, self.completed_files / self.total_files))
        return None


@dataclass(frozen=True)
class ProviderSetupStatus:
    state: ProviderSetupState
    local_size_bytes: int
    download_size_bytes: int | None
    progress: DownloadProgress | None = None
    message: str = ""
    actionable_error: str = ""

    @property
    def is_ready(self) -> bool:
        return self.state == ProviderSetupState.READY


@dataclass(frozen=True)
class ProviderSelection:
    voice_id: str
    language: str = AUTO_LANGUAGE
    quality_profile: SupertonicQualityProfile = SupertonicQualityProfile.BALANCED
    speed: float = SUPERTONIC_DEFAULT_SPEED

    def __post_init__(self) -> None:
        if not self.voice_id.strip():
            raise ValueError("Provider voice ID must not be empty.")


@dataclass(frozen=True)
class ProviderError(Exception):
    code: ProviderErrorCode
    message: str
    recoverable: bool = True

    def __str__(self) -> str:
        return self.message


def quality_option_for_profile(profile: SupertonicQualityProfile) -> SupertonicQualityOption:
    for option in SUPERTONIC_QUALITY_OPTIONS:
        if option.profile == profile:
            return option
    raise ValueError(f"Unsupported quality profile: {profile.value}")
