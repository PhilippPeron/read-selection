from __future__ import annotations

import uuid

from ..domain.models import PlaybackSession, PlaybackState
from .sentence_pipeline import segment_text
from .state_machine import PlaybackStateMachine


class PlaybackCoordinator:
    """Manages the playback lifecycle."""

    def __init__(self) -> None:
        self._sm = PlaybackStateMachine()
        self._session: PlaybackSession | None = None

    @property
    def state(self) -> PlaybackState:
        return self._sm.state

    @property
    def session(self) -> PlaybackSession | None:
        return self._session

    def load_text(self, text: str) -> PlaybackSession:
        """Prepare a new session, invalidating any previous one."""
        if self._sm.state not in {PlaybackState.IDLE, PlaybackState.CAPTURING}:
            self.stop()
        doc = segment_text(text)
        session = PlaybackSession(generation_id=uuid.uuid4(), document=doc)
        self._session = session
        return session

    def invalidate_generation(self) -> None:
        """Assign a new UUID to the current session so in-flight workers become stale."""
        if self._session is not None:
            self._session.generation_id = uuid.uuid4()

    def begin_preparing(self) -> None:
        self._sm.transition(PlaybackState.PREPARING)

    def begin_capture(self) -> None:
        """Invalidate active playback before entering the selection-capture phase."""
        if self._sm.state != PlaybackState.IDLE:
            self.stop()
        self._sm.transition(PlaybackState.CAPTURING)

    def capture_failed(self) -> None:
        if self._sm.state == PlaybackState.CAPTURING:
            self._sm.transition(PlaybackState.IDLE)

    def begin_buffering(self) -> None:
        self._sm.transition(PlaybackState.BUFFERING)

    def begin_playing(self) -> None:
        self._sm.transition(PlaybackState.PLAYING)

    def pause(self) -> None:
        if self._sm.can_transition(PlaybackState.PAUSED):
            self._sm.transition(PlaybackState.PAUSED)

    def resume(self) -> None:
        if self._sm.can_transition(PlaybackState.PLAYING):
            self._sm.transition(PlaybackState.PLAYING)

    def stop(self) -> None:
        """Transition through STOPPING→IDLE (or direct to IDLE) and invalidate generation."""
        if self._sm.state == PlaybackState.IDLE:
            pass
        elif self._sm.can_transition(PlaybackState.STOPPING):
            self._sm.transition(PlaybackState.STOPPING)
            self._sm.transition(PlaybackState.IDLE)
        elif self._sm.can_transition(PlaybackState.IDLE):
            self._sm.transition(PlaybackState.IDLE)
        else:
            raise RuntimeError(f"Cannot stop playback from {self._sm.state.value}")
        self.invalidate_generation()

    def complete(self) -> None:
        """Mark playback complete; leaves state as COMPLETED (do not auto-reset)."""
        self._sm.transition(PlaybackState.COMPLETED)

    def mark_error(self) -> None:
        if self._sm.state == PlaybackState.ERROR:
            return
        self._sm.transition(PlaybackState.ERROR)

    def reset_to_idle(self) -> None:
        """Return a recoverable terminal state to idle."""
        if self._sm.state == PlaybackState.IDLE:
            return
        self._sm.transition(PlaybackState.IDLE)

    def is_valid_generation(self, generation_id: uuid.UUID) -> bool:
        return self._session is not None and self._session.generation_id == generation_id

    def advance_sentence(self) -> bool:
        """Returns True if there's a next sentence."""
        if self._session is None:
            return False
        if self._session.current_sentence_index + 1 < len(self._session.document.sentences):
            self._session.current_sentence_index += 1
            return True
        return False

    def previous_sentence(self) -> bool:
        if self._session is None:
            return False
        if self._session.current_sentence_index > 0:
            self._session.current_sentence_index -= 1
            return True
        return False

    def seek_sentence(self, index: int) -> None:
        if self._session is None:
            return
        count = len(self._session.document.sentences)
        if count == 0:
            self._session.current_sentence_index = 0
            return
        self._session.current_sentence_index = max(0, min(index, count - 1))
