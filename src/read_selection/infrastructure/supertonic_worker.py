from __future__ import annotations

from multiprocessing import queues
from pathlib import Path
from typing import Any

from ..domain.worker_protocol import (
    CancelGenerationCommand,
    InitializeWorkerCommand,
    ReleaseSharedMemoryCommand,
    ShutdownWorkerCommand,
    SynthesizeSentenceCommand,
    WorkerAudioEvent,
    WorkerErrorEvent,
    WorkerProgressEvent,
    WorkerReadyEvent,
    command_from_payload,
    event_to_payload,
)
from .shared_audio import SharedAudioLease, create_shared_audio


def run_supertonic_worker(
    command_queue: queues.Queue[dict[str, Any]],
    event_queue: queues.Queue[dict[str, Any]],
) -> None:
    import numpy as np

    tts: Any | None = None
    available_builtin_voices: set[str] = set()
    custom_voice_dir: Path | None = None
    cached_styles: dict[str, Any] = {}
    cancelled_generations: set[str] = set()
    outstanding_audio: dict[str, SharedAudioLease] = {}
    while True:
        payload = command_queue.get()
        command = command_from_payload(payload)
        if isinstance(command, ShutdownWorkerCommand):
            for lease in outstanding_audio.values():
                lease.release()
            return
        if isinstance(command, CancelGenerationCommand):
            cancelled_generations.add(command.generation_id)
            continue
        if isinstance(command, ReleaseSharedMemoryCommand):
            if command.name in outstanding_audio:
                outstanding_audio.pop(command.name).release()
            continue
        if isinstance(command, InitializeWorkerCommand):
            try:
                event_queue.put(
                    event_to_payload(
                        WorkerProgressEvent(
                            stage="initializing",
                            message="Loading Supertonic model",
                        )
                    )
                )
                from supertonic import AVAILABLE_LANGUAGES, TTS
                from supertonic.config import MAX_SPEED, MAX_TOTAL_STEPS, MIN_SPEED, MIN_TOTAL_STEPS

                tts = TTS(
                    model=command.model_name,
                    model_dir=command.model_dir,
                    auto_download=False,
                )
                custom_voice_dir = Path(command.custom_voice_dir)
                custom_voice_dir.mkdir(parents=True, exist_ok=True)
                available_builtin_voices = set(tts.voice_style_names)
                custom_voice_ids = tuple(
                    path.stem for path in sorted(custom_voice_dir.glob("*.json"))
                )
                cached_styles.clear()
                cancelled_generations.clear()
                event_queue.put(
                    event_to_payload(
                        WorkerReadyEvent(
                            sample_rate=int(tts.sample_rate),
                            speed_min=float(MIN_SPEED),
                            speed_max=float(MAX_SPEED),
                            step_min=int(MIN_TOTAL_STEPS),
                            step_max=int(MAX_TOTAL_STEPS),
                            voice_ids=tuple(sorted(available_builtin_voices)) + custom_voice_ids,
                            language_codes=tuple(AVAILABLE_LANGUAGES),
                        )
                    )
                )
            except Exception:
                event_queue.put(
                    event_to_payload(
                        WorkerErrorEvent(
                            code="initialization_failed",
                            message=(
                                "Supertonic could not be initialized. Repair or re-download "
                                "the model assets and try again."
                            ),
                            recoverable=True,
                        )
                    )
                )
            continue
        if not isinstance(command, SynthesizeSentenceCommand):
            continue
        if tts is None or custom_voice_dir is None:
            event_queue.put(
                event_to_payload(
                    WorkerErrorEvent(
                        code="worker_not_ready",
                        message="Supertonic is not ready yet.",
                        generation_id=command.generation_id,
                        sentence_index=command.sentence_index,
                        recoverable=True,
                    )
                )
            )
            continue
        try:
            voice_style = _resolve_voice_style(
                tts=tts,
                voice_id=command.voice_id,
                available_builtin_voices=available_builtin_voices,
                custom_voice_dir=custom_voice_dir,
                cached_styles=cached_styles,
            )
            wav, _duration = tts.synthesize(
                command.text,
                voice_style=voice_style,
                total_steps=command.total_steps,
                speed=command.speed,
                lang=command.lang,
            )
            if command.generation_id in cancelled_generations:
                cancelled_generations.discard(command.generation_id)
                continue
            flat_wav = np.asarray(wav, dtype=np.float32).reshape(-1)
            lease = create_shared_audio(
                flat_wav.tobytes(order="C"),
                sample_rate=int(tts.sample_rate),
                channels=1,
            )
            outstanding_audio[lease.handle.name] = lease
            event_queue.put(
                event_to_payload(
                    WorkerAudioEvent(
                        generation_id=command.generation_id,
                        sentence_index=command.sentence_index,
                        audio=lease.handle,
                    )
                )
            )
        except Exception:
            cancelled_generations.discard(command.generation_id)
            event_queue.put(
                event_to_payload(
                    WorkerErrorEvent(
                        code="synthesis_failed",
                        message=(
                            "Supertonic could not synthesize this sentence. Check the selected "
                            "voice, quality, and model assets."
                        ),
                        generation_id=command.generation_id,
                        sentence_index=command.sentence_index,
                        recoverable=True,
                    )
                )
            )


def _resolve_voice_style(
    *,
    tts: Any,
    voice_id: str,
    available_builtin_voices: set[str],
    custom_voice_dir: Path,
    cached_styles: dict[str, Any],
) -> Any:
    if voice_id in cached_styles:
        return cached_styles[voice_id]
    if voice_id in available_builtin_voices:
        style = tts.get_voice_style(voice_id)
    else:
        style = tts.get_voice_style_from_path(custom_voice_dir / f"{voice_id}.json")
    cached_styles[voice_id] = style
    return style
