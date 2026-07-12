from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]


def _load(relative_path: str) -> dict[str, Any]:
    data = json.loads((ROOT / relative_path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"{relative_path} must contain a JSON object.")
    return cast(dict[str, Any], data)


def test_foreground_sizes_preserve_pointer_targets() -> None:
    tokens = _load("design/tokens.json")
    sizes = tokens["size"]

    assert sizes["pointerTarget"] >= 40
    assert sizes["compactHeight"] >= sizes["pointerTarget"]
    assert sizes["icon"] >= sizes["pointerTarget"]


def test_layouts_include_every_foreground_state() -> None:
    layouts = _load("design/layouts.json")["windows"]

    assert {
        "expandedForeground",
        "compactForeground",
        "iconForeground",
        "voiceChatForeground",
    } <= layouts.keys()


def test_voice_chat_has_no_push_to_talk() -> None:
    voice_chat = _load("design/layouts.json")["windows"]["voiceChatForeground"]

    assert voice_chat["startAction"] == "talk-about-this"
    assert "No push-to-talk control." in voice_chat["constraints"]


def test_capture_matrix_covers_required_app_classes() -> None:
    matrix = _load("design/compatibility-matrix.json")
    applications = {target["application"] for target in matrix["targets"]}

    assert "Windows Notepad" in applications
    assert "Microsoft Word" in applications
    assert "Firefox" in applications
    assert "Visual Studio Code" in applications
    assert "Microsoft Edge PDF viewer" in applications
