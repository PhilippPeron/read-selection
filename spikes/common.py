from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "spikes" / "results"


def environment_details() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "processor": platform.processor(),
        "logicalCpuCount": psutil.cpu_count(logical=True),
        "physicalCpuCount": psutil.cpu_count(logical=False),
        "totalMemoryBytes": memory.total,
    }


def write_result(name: str, payload: dict[str, Any]) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{name}.json"
    document = {
        "environment": environment_details(),
        **payload,
    }
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
