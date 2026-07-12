from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from read_selection.domain.provider_models import DownloadProgress
from read_selection.infrastructure.supertonic_assets import (
    DownloadCancellation,
    DownloadCancelledError,
    ModelManifest,
    ModelManifestFile,
    SupertonicAssetManager,
    SupertonicPaths,
)

_REQUIRED_FILES = (
    "onnx/tts.json",
    "onnx/unicode_indexer.json",
    "onnx/duration_predictor.onnx",
    "onnx/text_encoder.onnx",
    "onnx/vector_estimator.onnx",
    "onnx/vocoder.onnx",
)
_VOICE_IDS = ("M1", "M2", "M3", "M4", "M5", "F1", "F2", "F3", "F4", "F5")


class _StaticManifestSource:
    def __init__(self, manifest: ModelManifest) -> None:
        self._manifest = manifest

    def fetch_manifest(self) -> ModelManifest:
        return self._manifest


class _CancellingDownloader:
    def download(
        self,
        manifest: ModelManifest,
        target_dir: Path,
        cancellation: DownloadCancellation,
        progress: object,
    ) -> None:
        del manifest, progress
        target_dir.mkdir(parents=True)
        (target_dir / "partial.bin").write_bytes(b"partial")
        cancellation.cancel()
        raise DownloadCancelledError("Download cancelled.")


def _voice_bytes() -> bytes:
    return json.dumps(
        {
            "style_ttl": {"dims": [1], "data": [0.0]},
            "style_dp": {"dims": [1], "data": [0.0]},
        }
    ).encode()


def _install_valid_assets(paths: SupertonicPaths) -> ModelManifest:
    files: list[ModelManifestFile] = []
    for relative_path in _REQUIRED_FILES:
        content = relative_path.encode()
        target = paths.model_dir / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        files.append(
            ModelManifestFile(relative_path, len(content), hashlib.sha256(content).hexdigest())
        )
    for voice_id in _VOICE_IDS:
        content = _voice_bytes()
        relative_path = f"voice_styles/{voice_id}.json"
        target = paths.model_dir / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        files.append(
            ModelManifestFile(relative_path, len(content), hashlib.sha256(content).hexdigest())
        )
    manifest = ModelManifest("repo", "revision", tuple(files))
    paths.model_metadata_path.parent.mkdir(parents=True, exist_ok=True)
    paths.model_metadata_path.write_text(
        json.dumps(
            {
                "repo_id": manifest.repo_id,
                "revision": manifest.revision,
                "files": [
                    {
                        "relative_path": item.relative_path,
                        "size_bytes": item.size_bytes,
                        "sha256": item.sha256,
                    }
                    for item in manifest.files
                ],
            }
        ),
        encoding="utf-8",
    )
    return manifest


def test_validate_assets_detects_checksum_mismatch(tmp_path: Path) -> None:
    paths = SupertonicPaths(tmp_path)
    _install_valid_assets(paths)
    manager = SupertonicAssetManager(paths=paths)

    assert manager.validate_assets().is_ready is True

    target = paths.model_dir / "onnx/tts.json"
    original = target.read_bytes()
    target.write_bytes(bytes([original[0] ^ 0xFF]) + original[1:])

    result = manager.validate_assets()
    assert result.is_ready is False
    assert result.actionable_error == "Checksum mismatch for onnx/tts.json"


def test_cancelled_download_removes_staging_directory(tmp_path: Path) -> None:
    paths = SupertonicPaths(tmp_path)
    manifest = ModelManifest("repo", "revision", ())
    manager = SupertonicAssetManager(
        paths=paths,
        manifest_source=_StaticManifestSource(manifest),
        downloader=_CancellingDownloader(),
    )

    with pytest.raises(DownloadCancelledError):
        manager.download_or_repair(
            cancellation=DownloadCancellation(),
            progress=lambda progress: _assert_progress(progress),
        )

    assert list(paths.provider_dir.glob(".model-download-*")) == []
    assert paths.model_dir.exists() is False


def test_remove_assets_cleans_model_metadata_and_staging(tmp_path: Path) -> None:
    paths = SupertonicPaths(tmp_path)
    _install_valid_assets(paths)
    staging_dir = paths.provider_dir / ".model-download-partial"
    staging_dir.mkdir()
    (staging_dir / "partial.bin").write_bytes(b"partial")

    SupertonicAssetManager(paths=paths).remove_assets()

    assert paths.model_dir.exists() is False
    assert paths.model_metadata_path.exists() is False
    assert staging_dir.exists() is False


def _assert_progress(progress: DownloadProgress) -> None:
    assert progress.phase == "validating_manifest"
