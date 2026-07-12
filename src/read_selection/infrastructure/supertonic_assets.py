from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from functools import reduce
from operator import mul
from pathlib import Path
from typing import Protocol

from huggingface_hub import HfApi, hf_hub_download

from ..domain.provider_models import (
    DownloadProgress,
    ProviderError,
    ProviderErrorCode,
    ProviderSetupState,
    ProviderSetupStatus,
    VoiceKind,
    VoiceOption,
)

SUPERTONIC_MODEL_NAME = "supertonic-3"
SUPERTONIC_REPO_ID = "Supertone/supertonic-3"
SUPERTONIC_REVISION = "724fb5abbf5502583fb520898d45929e62f02c0b"
MODEL_METADATA_FILENAME = "manifest.json"

_REQUIRED_MODEL_FILES: tuple[str, ...] = (
    "onnx/tts.json",
    "onnx/unicode_indexer.json",
    "onnx/duration_predictor.onnx",
    "onnx/text_encoder.onnx",
    "onnx/vector_estimator.onnx",
    "onnx/vocoder.onnx",
)
_BUILTIN_VOICE_IDS = frozenset(("M1", "M2", "M3", "M4", "M5", "F1", "F2", "F3", "F4", "F5"))
_SAFE_VOICE_ID = re.compile(r"^[A-Za-z0-9_-]{1,50}$")


def default_app_data_root() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "ReadSelection"
    return Path.home() / "AppData" / "Local" / "ReadSelection"


@dataclass(frozen=True)
class SupertonicPaths:
    root_dir: Path

    @property
    def provider_dir(self) -> Path:
        return self.root_dir / "supertonic"

    @property
    def model_dir(self) -> Path:
        return self.provider_dir / "model"

    @property
    def voices_dir(self) -> Path:
        return self.provider_dir / "voices"

    @property
    def model_metadata_path(self) -> Path:
        return self.provider_dir / MODEL_METADATA_FILENAME

    @property
    def staging_parent(self) -> Path:
        return self.provider_dir


@dataclass(frozen=True)
class ModelManifestFile:
    relative_path: str
    size_bytes: int | None
    sha256: str | None = None

    def __post_init__(self) -> None:
        _safe_relative_path(self.relative_path)
        if self.size_bytes is not None and self.size_bytes < 0:
            raise ValueError("Manifest file size must not be negative.")
        if self.sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValueError("Manifest SHA-256 must contain 64 lowercase hexadecimal characters.")


@dataclass(frozen=True)
class ModelManifest:
    repo_id: str
    revision: str
    files: tuple[ModelManifestFile, ...]

    @property
    def total_bytes(self) -> int | None:
        sizes = [file.size_bytes for file in self.relevant_model_files()]
        if any(size is None for size in sizes):
            return None
        return sum(size for size in sizes if size is not None)

    def relevant_model_files(self) -> tuple[ModelManifestFile, ...]:
        return tuple(
            file
            for file in self.files
            if file.relative_path.startswith("onnx/")
            or file.relative_path.startswith("voice_styles/")
        )


class DownloadCancelledError(Exception):
    pass


class DownloadCancellation:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()


class ModelManifestSource(Protocol):
    def fetch_manifest(self) -> ModelManifest: ...


class ModelDownloader(Protocol):
    def download(
        self,
        manifest: ModelManifest,
        target_dir: Path,
        cancellation: DownloadCancellation,
        progress: ProgressCallback,
    ) -> None: ...


type ProgressCallback = Callable[[DownloadProgress], None]


class HuggingFaceManifestSource:
    def __init__(
        self,
        repo_id: str = SUPERTONIC_REPO_ID,
        revision: str = SUPERTONIC_REVISION,
    ) -> None:
        self._repo_id = repo_id
        self._revision = revision
        self._api = HfApi()

    def fetch_manifest(self) -> ModelManifest:
        info = self._api.model_info(
            self._repo_id,
            revision=self._revision,
            files_metadata=True,
        )
        siblings = info.siblings or []
        files = tuple(
            ModelManifestFile(
                relative_path=sibling.rfilename,
                size_bytes=sibling.size,
                sha256=sibling.lfs.sha256 if sibling.lfs is not None else None,
            )
            for sibling in siblings
        )
        return ModelManifest(repo_id=self._repo_id, revision=self._revision, files=files)


class HuggingFaceDownloader:
    def download(
        self,
        manifest: ModelManifest,
        target_dir: Path,
        cancellation: DownloadCancellation,
        progress: ProgressCallback,
    ) -> None:
        target_dir.mkdir(parents=True, exist_ok=True)
        files = manifest.relevant_model_files()
        total_files = len(files)
        total_bytes = manifest.total_bytes
        completed_bytes = 0
        for completed_files, file in enumerate(files):
            if cancellation.is_cancelled:
                raise DownloadCancelledError("Download cancelled.")
            progress(
                DownloadProgress(
                    phase="downloading",
                    completed_files=completed_files,
                    total_files=total_files,
                    completed_bytes=completed_bytes,
                    total_bytes=total_bytes,
                    current_item=file.relative_path,
                )
            )
            relative = _safe_relative_path(file.relative_path)
            hf_hub_download(
                manifest.repo_id,
                relative.name,
                subfolder=(
                    str(relative.parent).replace("\\", "/")
                    if relative.parent != Path(".")
                    else None
                ),
                revision=manifest.revision,
                local_dir=target_dir,
                force_download=True,
            )
            if file.size_bytes is not None:
                completed_bytes += file.size_bytes
            progress(
                DownloadProgress(
                    phase="downloading",
                    completed_files=completed_files + 1,
                    total_files=total_files,
                    completed_bytes=completed_bytes,
                    total_bytes=total_bytes,
                    current_item=file.relative_path,
                )
            )


@dataclass(frozen=True)
class AssetValidationResult:
    is_ready: bool
    local_size_bytes: int
    message: str = ""
    actionable_error: str = ""


class SupertonicAssetManager:
    def __init__(
        self,
        paths: SupertonicPaths | None = None,
        manifest_source: ModelManifestSource | None = None,
        downloader: ModelDownloader | None = None,
    ) -> None:
        self._paths = paths or SupertonicPaths(default_app_data_root())
        self._manifest_source = manifest_source or HuggingFaceManifestSource()
        self._downloader = downloader or HuggingFaceDownloader()

    @property
    def paths(self) -> SupertonicPaths:
        return self._paths

    def ensure_directories(self) -> None:
        self._paths.provider_dir.mkdir(parents=True, exist_ok=True)
        self._paths.voices_dir.mkdir(parents=True, exist_ok=True)

    def local_model_size_bytes(self) -> int:
        return _directory_size(self._paths.model_dir)

    def discover_download_size_bytes(self) -> int | None:
        try:
            manifest = self._read_local_manifest()
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None
        return manifest.total_bytes if manifest is not None else None

    def refresh_status(self) -> ProviderSetupStatus:
        validation = self.validate_assets()
        if validation.is_ready:
            state = ProviderSetupState.READY
        elif self._paths.model_dir.exists():
            state = ProviderSetupState.REPAIR_REQUIRED
        else:
            state = ProviderSetupState.SETUP_REQUIRED
        return ProviderSetupStatus(
            state=state,
            local_size_bytes=validation.local_size_bytes,
            download_size_bytes=self.discover_download_size_bytes(),
            message=validation.message,
            actionable_error=validation.actionable_error,
        )

    def validate_assets(self) -> AssetValidationResult:
        model_dir = self._paths.model_dir
        local_size = _directory_size(model_dir)
        if not model_dir.exists():
            return AssetValidationResult(
                False,
                0,
                actionable_error="Model assets are not installed.",
            )

        for relative_path in _REQUIRED_MODEL_FILES:
            if not (model_dir / relative_path).is_file():
                return AssetValidationResult(
                    False,
                    local_size,
                    actionable_error=f"Missing required model file: {relative_path}",
                )

        try:
            metadata_manifest = self._read_local_manifest()
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return AssetValidationResult(
                False,
                local_size,
                actionable_error="The local model manifest is invalid.",
            )
        if metadata_manifest is not None:
            for file in metadata_manifest.relevant_model_files():
                full_path = model_dir / _safe_relative_path(file.relative_path)
                if not full_path.is_file():
                    return AssetValidationResult(
                        False,
                        local_size,
                        actionable_error=f"Missing downloaded file: {file.relative_path}",
                    )
                if file.size_bytes is not None and full_path.stat().st_size != file.size_bytes:
                    return AssetValidationResult(
                        False,
                        local_size,
                        actionable_error=f"Unexpected file size for {file.relative_path}",
                    )
                if file.sha256 is not None and _sha256(full_path) != file.sha256:
                    return AssetValidationResult(
                        False,
                        local_size,
                        actionable_error=f"Checksum mismatch for {file.relative_path}",
                    )

        voice_dir = model_dir / "voice_styles"
        voice_files = sorted(voice_dir.glob("*.json"))
        voice_ids = {path.stem for path in voice_files}
        if not _BUILTIN_VOICE_IDS.issubset(voice_ids):
            return AssetValidationResult(
                False,
                local_size,
                actionable_error=(
                    "One or more preset voices are missing from the downloaded assets."
                ),
            )
        for voice_path in voice_files:
            validation = validate_voice_file(voice_path)
            if validation is not None:
                return AssetValidationResult(False, local_size, actionable_error=validation)

        return AssetValidationResult(True, local_size)

    def download_or_repair(
        self,
        *,
        cancellation: DownloadCancellation,
        progress: ProgressCallback,
    ) -> None:
        self.ensure_directories()
        manifest = self._load_manifest()
        temp_dir = self._paths.staging_parent / f".model-download-{uuid.uuid4().hex}"
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
        try:
            progress(
                DownloadProgress(
                    phase="validating_manifest",
                    completed_files=0,
                    total_files=len(manifest.relevant_model_files()),
                    completed_bytes=0,
                    total_bytes=manifest.total_bytes,
                    current_item="manifest",
                )
            )
            self._downloader.download(manifest, temp_dir, cancellation, progress)
            if cancellation.is_cancelled:
                raise DownloadCancelledError("Download cancelled.")
            validation = self._validate_downloaded_directory(temp_dir, manifest)
            if validation is not None:
                raise ProviderError(
                    ProviderErrorCode.VALIDATION_FAILED,
                    validation,
                    recoverable=True,
                )
            self._promote_download(temp_dir, manifest)
        except DownloadCancelledError:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise

    def remove_assets(self) -> None:
        if self._paths.model_dir.exists():
            shutil.rmtree(self._paths.model_dir)
        if self._paths.model_metadata_path.exists():
            self._paths.model_metadata_path.unlink()
        for staging_path in self._paths.staging_parent.glob(".model-*"):
            if staging_path.is_dir():
                shutil.rmtree(staging_path, ignore_errors=True)
            else:
                staging_path.unlink(missing_ok=True)

    def list_custom_voices(self) -> tuple[VoiceOption, ...]:
        self.ensure_directories()
        voices: list[VoiceOption] = []
        for path in sorted(self._paths.voices_dir.glob("*.json")):
            if validate_voice_file(path) is None:
                voices.append(
                    VoiceOption(
                        voice_id=path.stem,
                        display_name=path.stem,
                        kind=VoiceKind.CUSTOM,
                        source_path=path,
                    )
                )
        return tuple(voices)

    def import_custom_voice(self, source_path: Path) -> VoiceOption:
        self.ensure_directories()
        validation_error = validate_voice_file(source_path)
        if validation_error is not None:
            raise ProviderError(
                ProviderErrorCode.VALIDATION_FAILED,
                validation_error,
                recoverable=True,
            )
        voice_id = source_path.stem
        if not _SAFE_VOICE_ID.fullmatch(voice_id) or voice_id in _BUILTIN_VOICE_IDS:
            raise ProviderError(
                ProviderErrorCode.VALIDATION_FAILED,
                "Voice filename must use 1-50 letters, numbers, underscores, or hyphens "
                "and must not replace a preset voice.",
                recoverable=True,
            )
        target_path = self._paths.voices_dir / f"{voice_id}.json"
        if target_path.exists():
            raise ProviderError(
                ProviderErrorCode.VALIDATION_FAILED,
                f"A custom voice named {voice_id} already exists.",
                recoverable=True,
            )
        temp_path = self._paths.voices_dir / f".{voice_id}-{uuid.uuid4().hex}.tmp"
        temp_path.write_text(source_path.read_text(encoding="utf-8"), encoding="utf-8")
        temp_error = validate_voice_file(temp_path)
        if temp_error is not None:
            temp_path.unlink(missing_ok=True)
            raise ProviderError(
                ProviderErrorCode.VALIDATION_FAILED,
                temp_error,
                recoverable=True,
            )
        temp_path.replace(target_path)
        return VoiceOption(
            voice_id=voice_id,
            display_name=voice_id,
            kind=VoiceKind.CUSTOM,
            source_path=target_path,
        )

    def _load_manifest(self) -> ModelManifest:
        return self._manifest_source.fetch_manifest()

    def _promote_download(self, temp_dir: Path, manifest: ModelManifest) -> None:
        backup_dir = self._paths.staging_parent / f".model-backup-{uuid.uuid4().hex}"
        try:
            if self._paths.model_dir.exists():
                if backup_dir.exists():
                    shutil.rmtree(backup_dir)
                self._paths.model_dir.replace(backup_dir)
            temp_dir.replace(self._paths.model_dir)
            _write_json(self._paths.model_metadata_path, _manifest_to_json(manifest))
            if backup_dir.exists():
                shutil.rmtree(backup_dir)
        except Exception:
            if self._paths.model_dir.exists():
                shutil.rmtree(self._paths.model_dir, ignore_errors=True)
            if backup_dir.exists():
                backup_dir.replace(self._paths.model_dir)
            raise

    def _validate_downloaded_directory(
        self,
        temp_dir: Path,
        manifest: ModelManifest,
    ) -> str | None:
        for relative_path in _REQUIRED_MODEL_FILES:
            if not (temp_dir / relative_path).is_file():
                return f"Downloaded assets are missing {relative_path}."
        for file in manifest.relevant_model_files():
            full_path = temp_dir / _safe_relative_path(file.relative_path)
            if not full_path.is_file():
                return f"Downloaded assets are missing {file.relative_path}."
            if file.size_bytes is not None and full_path.stat().st_size != file.size_bytes:
                return f"Downloaded file size mismatch for {file.relative_path}."
            if file.sha256 is not None and _sha256(full_path) != file.sha256:
                return f"Downloaded checksum mismatch for {file.relative_path}."
        voice_files = sorted((temp_dir / "voice_styles").glob("*.json"))
        if not _BUILTIN_VOICE_IDS.issubset({path.stem for path in voice_files}):
            return "Downloaded assets did not include every preset voice."
        for voice_path in voice_files:
            validation = validate_voice_file(voice_path)
            if validation is not None:
                return validation
        return None

    def _read_local_manifest(self) -> ModelManifest | None:
        if not self._paths.model_metadata_path.is_file():
            return None
        raw = json.loads(self._paths.model_metadata_path.read_text(encoding="utf-8"))
        return _manifest_from_json(raw)


def validate_voice_file(path: Path) -> str | None:
    if not path.is_file():
        return f"Voice file not found: {path.name}"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return f"Voice file {path.name} is not valid JSON."
    return validate_voice_payload(raw)


def validate_voice_payload(payload: object) -> str | None:
    if not isinstance(payload, dict):
        return "Voice data must be a JSON object."
    for key in ("style_ttl", "style_dp"):
        section = payload.get(key)
        if not isinstance(section, dict):
            return f"Voice data is missing the {key} section."
        dims = section.get("dims")
        data = section.get("data")
        if not isinstance(dims, list) or not dims:
            return f"Voice section {key} must contain a non-empty dims list."
        if not all(isinstance(value, int) and value > 0 for value in dims):
            return f"Voice section {key} dims must be positive integers."
        if not isinstance(data, list):
            return f"Voice section {key} must contain a data array."
        if reduce(mul, dims, 1) != len(data):
            return f"Voice section {key} data length does not match dims."
        if not all(
            isinstance(value, int | float) and math.isfinite(float(value)) for value in data
        ):
            return f"Voice section {key} data must contain only finite numbers."
    return None


def _directory_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _safe_relative_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not value or ".." in path.parts:
        raise ValueError(f"Unsafe manifest path: {value!r}")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _manifest_to_json(manifest: ModelManifest) -> dict[str, object]:
    return {
        "repo_id": manifest.repo_id,
        "revision": manifest.revision,
        "files": [
            {
                "relative_path": file.relative_path,
                "size_bytes": file.size_bytes,
                "sha256": file.sha256,
            }
            for file in manifest.files
        ],
    }


def _manifest_from_json(payload: dict[str, object]) -> ModelManifest:
    files_data = payload.get("files")
    if not isinstance(files_data, list):
        raise ValueError("Invalid manifest file list.")
    files = tuple(
        ModelManifestFile(
            relative_path=str(file["relative_path"]),
            size_bytes=None if file.get("size_bytes") is None else int(file["size_bytes"]),
            sha256=None if file.get("sha256") is None else str(file["sha256"]),
        )
        for file in files_data
        if isinstance(file, dict) and "relative_path" in file
    )
    return ModelManifest(
        repo_id=str(payload["repo_id"]),
        revision=str(payload["revision"]),
        files=files,
    )
