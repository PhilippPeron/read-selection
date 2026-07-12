from __future__ import annotations

from ..domain.models import PlaybackState

_VALID_TRANSITIONS: dict[PlaybackState, frozenset[PlaybackState]] = {
    PlaybackState.IDLE: frozenset({PlaybackState.CAPTURING, PlaybackState.PREPARING}),
    PlaybackState.CAPTURING: frozenset(
        {PlaybackState.PREPARING, PlaybackState.IDLE, PlaybackState.ERROR}
    ),
    PlaybackState.PREPARING: frozenset(
        {PlaybackState.BUFFERING, PlaybackState.ERROR, PlaybackState.IDLE}
    ),
    PlaybackState.BUFFERING: frozenset(
        {PlaybackState.PLAYING, PlaybackState.ERROR, PlaybackState.IDLE}
    ),
    PlaybackState.PLAYING: frozenset(
        {
            PlaybackState.PAUSED,
            PlaybackState.STOPPING,
            PlaybackState.COMPLETED,
            PlaybackState.ERROR,
            PlaybackState.PREPARING,
        }
    ),
    PlaybackState.PAUSED: frozenset(
        {
            PlaybackState.PLAYING,
            PlaybackState.STOPPING,
            PlaybackState.IDLE,
            PlaybackState.PREPARING,
            PlaybackState.ERROR,
        }
    ),
    PlaybackState.STOPPING: frozenset({PlaybackState.IDLE}),
    PlaybackState.COMPLETED: frozenset({PlaybackState.IDLE, PlaybackState.PREPARING}),
    PlaybackState.ERROR: frozenset({PlaybackState.IDLE}),
}


class InvalidTransitionError(Exception):
    pass


class PlaybackStateMachine:
    def __init__(self) -> None:
        self._state = PlaybackState.IDLE

    @property
    def state(self) -> PlaybackState:
        return self._state

    def transition(self, new_state: PlaybackState) -> None:
        allowed = _VALID_TRANSITIONS.get(self._state, frozenset())
        if new_state not in allowed:
            raise InvalidTransitionError(f"Cannot transition from {self._state} to {new_state}")
        self._state = new_state

    def can_transition(self, new_state: PlaybackState) -> bool:
        return new_state in _VALID_TRANSITIONS.get(self._state, frozenset())
