from __future__ import annotations

import uuid

from read_selection.application.coordinator import PlaybackCoordinator
from read_selection.domain.models import PlaybackState


def test_new_session_invalidates_old_generation() -> None:
    coord = PlaybackCoordinator()
    session1 = coord.load_text("First text.")
    gen_id_1 = session1.generation_id

    session2 = coord.load_text("Second text.")
    gen_id_2 = session2.generation_id

    assert gen_id_1 != gen_id_2
    assert not coord.is_valid_generation(gen_id_1)
    assert coord.is_valid_generation(gen_id_2)


def test_stale_generation_id_rejected() -> None:
    coord = PlaybackCoordinator()
    coord.load_text("Some text.")
    stale_id = uuid.uuid4()
    assert not coord.is_valid_generation(stale_id)


def test_current_generation_is_valid() -> None:
    coord = PlaybackCoordinator()
    session = coord.load_text("Some text.")
    assert coord.is_valid_generation(session.generation_id)


def test_invalidate_generation_creates_new_id() -> None:
    coord = PlaybackCoordinator()
    session = coord.load_text("Hello world.")
    old_id = session.generation_id
    coord.invalidate_generation()
    assert not coord.is_valid_generation(old_id)
    assert coord.session is not None
    assert coord.session.generation_id != old_id


def test_stop_from_playing_invalidates_generation() -> None:
    coord = PlaybackCoordinator()
    session = coord.load_text("Hello world.")
    coord.begin_preparing()
    coord.begin_buffering()
    coord.begin_playing()
    gen_id = session.generation_id
    coord.stop()
    assert coord.state == PlaybackState.IDLE
    assert not coord.is_valid_generation(gen_id)


def test_complete_exposes_completed_state() -> None:
    coord = PlaybackCoordinator()
    coord.load_text("Hello.")
    coord.begin_preparing()
    coord.begin_buffering()
    coord.begin_playing()
    coord.complete()
    assert coord.state == PlaybackState.COMPLETED


def test_replay_from_completed_starts_at_sentence_zero() -> None:
    coord = PlaybackCoordinator()
    coord.load_text("First. Second. Third.")
    coord.begin_preparing()
    coord.begin_buffering()
    coord.begin_playing()
    coord.advance_sentence()
    coord.advance_sentence()
    assert coord.session is not None
    assert coord.session.current_sentence_index == 2
    coord.complete()
    coord.seek_sentence(0)
    coord.invalidate_generation()
    assert coord.session.current_sentence_index == 0


def test_stale_result_after_stop_is_rejected() -> None:
    coord = PlaybackCoordinator()
    session = coord.load_text("Hello.")
    coord.begin_preparing()
    coord.begin_buffering()
    coord.begin_playing()
    gen_before_stop = session.generation_id
    coord.stop()
    assert not coord.is_valid_generation(gen_before_stop)


def test_replacement_text_recovers_from_error() -> None:
    coord = PlaybackCoordinator()
    failed_session = coord.load_text("This fails.")
    coord.begin_preparing()
    coord.mark_error()

    replacement = coord.load_text("This succeeds.")

    assert coord.state == PlaybackState.IDLE
    assert replacement.generation_id != failed_session.generation_id
    assert replacement.document.sentences[0].text == "This succeeds."
