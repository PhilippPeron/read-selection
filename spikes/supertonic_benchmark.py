from __future__ import annotations

import argparse
import contextlib
import inspect
import multiprocessing
import os
import time
import traceback
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import psutil

from spikes.common import write_result

MODEL_NAME = "supertonic-3"
VOICE_NAME = "M1"
BALANCED_STEPS = 8
SPEED = 1.05
BENCHMARK_TEXT = "Read Selection starts speaking as soon as the first sentence is ready."
CANCEL_PROBE_TEXT = " ".join(
    [
        "This deliberately long sentence measures whether a synchronous Supertonic inference "
        "call can be cancelled cooperatively or must be isolated by the worker boundary."
    ]
    * 20
)
RESULT_TIMEOUT_SECONDS = 900


def _directory_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _file_count(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for item in path.rglob("*") if item.is_file())


def _worker(cache_dir: str, connection: Connection) -> None:
    try:
        process = psutil.Process()
        baseline_rss = process.memory_info().rss

        phase_started = time.perf_counter()
        from supertonic import TTS
        from supertonic.loader import download_model, has_all_onnx_modules

        import_ms = (time.perf_counter() - phase_started) * 1_000
        after_import_rss = process.memory_info().rss

        assets_ready_before = has_all_onnx_modules(cache_dir)
        phase_started = time.perf_counter()
        if not assets_ready_before:
            download_model(cache_dir, MODEL_NAME)
        setup_download_ms = (time.perf_counter() - phase_started) * 1_000

        phase_started = time.perf_counter()
        tts = TTS(
            model=MODEL_NAME,
            model_dir=cache_dir,
            auto_download=False,
        )
        model_load_ms = (time.perf_counter() - phase_started) * 1_000
        after_load_rss = process.memory_info().rss
        style = tts.get_voice_style(VOICE_NAME)

        syntheses: list[dict[str, Any]] = []
        for label in ("first", "warm-1", "warm-2"):
            phase_started = time.perf_counter()
            wav, duration = tts.synthesize(
                BENCHMARK_TEXT,
                voice_style=style,
                total_steps=BALANCED_STEPS,
                speed=SPEED,
                lang="en",
            )
            synthesis_seconds = time.perf_counter() - phase_started
            sample_count = int(wav.shape[-1])
            sdk_audio_seconds = float(duration[0])
            pcm_audio_seconds = sample_count / tts.sample_rate
            syntheses.append(
                {
                    "label": label,
                    "synthesisMs": round(synthesis_seconds * 1_000, 3),
                    "audioDurationMs": round(pcm_audio_seconds * 1_000, 3),
                    "sdkReportedDurationMs": round(sdk_audio_seconds * 1_000, 3),
                    "durationDifferenceMs": round(
                        (pcm_audio_seconds - sdk_audio_seconds) * 1_000,
                        3,
                    ),
                    "realTimeFactor": round(synthesis_seconds / pcm_audio_seconds, 4),
                    "sampleCount": sample_count,
                    "rssBytes": process.memory_info().rss,
                }
            )

        supports_cooperative_cancel = "cancel" in inspect.signature(TTS.synthesize).parameters
        connection.send(
            {
                "status": "ready",
                "metrics": {
                    "model": MODEL_NAME,
                    "voice": VOICE_NAME,
                    "sampleRate": tts.sample_rate,
                    "availableVoiceCount": len(tts.voice_style_names),
                    "importMs": round(import_ms, 3),
                    "setupDownloadMs": round(setup_download_ms, 3),
                    "modelLoadMs": round(model_load_ms, 3),
                    "rss": {
                        "baselineBytes": baseline_rss,
                        "afterImportBytes": after_import_rss,
                        "afterModelLoadBytes": after_load_rss,
                        "afterWarmRunsBytes": process.memory_info().rss,
                    },
                    "syntheses": syntheses,
                    "cooperativeCancellationParameter": supports_cooperative_cancel,
                },
            }
        )

        command = connection.recv()
        if command != "cancel-probe":
            raise ValueError(f"Unexpected benchmark command: {command}")
        connection.send({"status": "cancel-probe-started"})
        tts.synthesize(
            CANCEL_PROBE_TEXT,
            voice_style=style,
            total_steps=BALANCED_STEPS,
            speed=SPEED,
            lang="en",
        )
        connection.send({"status": "cancel-probe-completed"})
    except Exception as error:
        connection.send(
            {
                "status": "error",
                "errorType": type(error).__name__,
                "message": str(error),
                "traceback": traceback.format_exc(),
            }
        )
        raise
    finally:
        connection.close()


def _default_cache_dir() -> Path:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    return local_app_data / "ReadSelection" / "milestone-0" / "supertonic3"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, default=_default_cache_dir())
    parser.add_argument("--cancel-delay-ms", type=int, default=150)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    cache_dir = args.cache_dir.resolve()
    cache_existed = cache_dir.exists() and _directory_size(cache_dir) > 0
    cache_size_before = _directory_size(cache_dir)
    started = time.perf_counter()

    context = multiprocessing.get_context("spawn")
    parent_connection, child_connection = context.Pipe()
    process = context.Process(
        target=_worker,
        args=(str(cache_dir), child_connection),
        name="supertonic-benchmark-worker",
    )
    process.start()
    child_connection.close()
    worker_process = psutil.Process(process.pid)
    peak_worker_rss = 0
    deadline = time.perf_counter() + RESULT_TIMEOUT_SECONDS

    while not parent_connection.poll(0.05):
        if time.perf_counter() >= deadline:
            process.terminate()
            process.join(5)
            raise TimeoutError("Timed out waiting for the Supertonic benchmark worker.")
        if not process.is_alive():
            raise RuntimeError(
                f"Supertonic benchmark worker exited before reporting results: {process.exitcode}"
            )
        try:
            peak_worker_rss = max(peak_worker_rss, worker_process.memory_info().rss)
        except psutil.NoSuchProcess:
            break

    worker_result = parent_connection.recv()
    warm_runs_completed_at = time.perf_counter()
    if worker_result.get("status") == "error":
        process.join(5)
        raise RuntimeError(
            f"{worker_result['errorType']}: {worker_result['message']}\n"
            f"{worker_result['traceback']}"
        )
    if worker_result.get("status") != "ready":
        process.terminate()
        process.join(5)
        raise RuntimeError(f"Unexpected worker result: {worker_result}")

    with contextlib.suppress(psutil.NoSuchProcess):
        peak_worker_rss = max(peak_worker_rss, worker_process.memory_info().rss)

    parent_connection.send("cancel-probe")
    if not parent_connection.poll(30):
        process.terminate()
        process.join(5)
        raise TimeoutError("Worker did not start the cancellation probe.")
    cancel_started = parent_connection.recv()
    if cancel_started.get("status") != "cancel-probe-started":
        process.terminate()
        process.join(5)
        raise RuntimeError(f"Unexpected cancellation probe response: {cancel_started}")

    time.sleep(args.cancel_delay_ms / 1_000)
    cancel_started_at = time.perf_counter()
    process.terminate()
    process.join(10)
    hard_cancel_ms = (time.perf_counter() - cancel_started_at) * 1_000
    if process.is_alive():
        process.kill()
        process.join(5)

    cache_size_after = _directory_size(cache_dir)
    metrics = worker_result["metrics"]
    metrics.update(
        {
            "workerStartThroughWarmRunsMs": round(
                (warm_runs_completed_at - started) * 1_000,
                3,
            ),
            "peakWorkerRssBytesObserved": peak_worker_rss,
            "cache": {
                "path": str(cache_dir),
                "existedBefore": cache_existed,
                "benchmarkState": "warm-cache" if cache_existed else "cold-cache",
                "sizeBeforeBytes": cache_size_before,
                "sizeAfterBytes": cache_size_after,
                "downloadedBytesEstimate": max(0, cache_size_after - cache_size_before),
                "fileCount": _file_count(cache_dir),
            },
            "cancellation": {
                "sdkCooperativeCancellation": metrics.pop("cooperativeCancellationParameter"),
                "probeDelayMs": args.cancel_delay_ms,
                "workerTerminationMs": round(hard_cancel_ms, 3),
                "workerExitCode": process.exitcode,
                "workerExitCodeInterpretation": (
                    "Python normalizes its Windows TerminateProcess sentinel to -SIGTERM."
                ),
                "decision": (
                    "Treat synthesis as non-cooperative. Use sentence-sized requests and "
                    "generation IDs for normal cancellation; reserve worker termination for "
                    "shutdown or recovery."
                ),
            },
        }
    )

    result_name = (
        "supertonic_benchmark_warm_cache" if cache_existed else "supertonic_benchmark_cold_cache"
    )
    path = write_result(result_name, {"success": True, "benchmark": metrics})
    print(f"result={path}")
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
