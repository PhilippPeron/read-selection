from __future__ import annotations

import pytest

from read_selection.application.state_machine import (
    InvalidTransitionError,
    PlaybackStateMachine,
)
from read_selection.domain.models import PlaybackState


def test_initial_state_is_idle() -> None:
    sm = PlaybackStateMachine()
    assert sm.state == PlaybackState.IDLE


def test_valid_full_playback_path() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.PREPARING)
    sm.transition(PlaybackState.BUFFERING)
    sm.transition(PlaybackState.PLAYING)
    sm.transition(PlaybackState.COMPLETED)


def test_capture_to_playback_path() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.CAPTURING)
    sm.transition(PlaybackState.PREPARING)
    sm.transition(PlaybackState.BUFFERING)
    sm.transition(PlaybackState.PLAYING)


def test_capture_failure_returns_to_idle() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.CAPTURING)
    sm.transition(PlaybackState.IDLE)


def test_pause_and_resume() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.PREPARING)
    sm.transition(PlaybackState.BUFFERING)
    sm.transition(PlaybackState.PLAYING)
    sm.transition(PlaybackState.PAUSED)
    sm.transition(PlaybackState.PLAYING)


def test_stop_from_playing() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.PREPARING)
    sm.transition(PlaybackState.BUFFERING)
    sm.transition(PlaybackState.PLAYING)
    sm.transition(PlaybackState.STOPPING)
    sm.transition(PlaybackState.IDLE)


def test_invalid_transition_raises() -> None:
    sm = PlaybackStateMachine()
    with pytest.raises(InvalidTransitionError):
        sm.transition(PlaybackState.PLAYING)


def test_invalid_transition_from_playing_to_idle() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.PREPARING)
    sm.transition(PlaybackState.BUFFERING)
    sm.transition(PlaybackState.PLAYING)
    with pytest.raises(InvalidTransitionError):
        sm.transition(PlaybackState.IDLE)


def test_can_transition() -> None:
    sm = PlaybackStateMachine()
    assert sm.can_transition(PlaybackState.PREPARING)
    assert not sm.can_transition(PlaybackState.PLAYING)
    assert not sm.can_transition(PlaybackState.PAUSED)


def test_error_returns_to_idle() -> None:
    sm = PlaybackStateMachine()
    sm.transition(PlaybackState.PREPARING)
    sm.transition(PlaybackState.ERROR)
    sm.transition(PlaybackState.IDLE)
