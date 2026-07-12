from __future__ import annotations

import pytest

from read_selection.application.markdown_normalizer import (
    looks_like_markdown,
    normalize_text,
    truncate_text,
)
from read_selection.domain.models import SelectionTooLargeError


def test_looks_like_markdown_detects_headings_and_lists() -> None:
    assert looks_like_markdown("# Title\n\nBody") is True
    assert looks_like_markdown("- item one\n- item two") is True
    assert looks_like_markdown("1. first\n2. second") is True


def test_looks_like_markdown_ignores_plain_prose_with_punctuation() -> None:
    assert looks_like_markdown("It's a nice day, isn't it? *sigh*") is False
    assert looks_like_markdown("Plain sentence without any markers.") is False


def test_normalize_plain_text_collapses_whitespace() -> None:
    doc = normalize_text("  Hello   world.  \n\n\n\nSecond   line.  ")
    assert doc.text == "Hello world. \n\nSecond line."
    assert doc.is_markdown is False


def test_normalize_text_strips_control_characters() -> None:
    doc = normalize_text("Hello\x00\x01 world\x7f.")
    assert doc.text == "Hello world."


def test_normalize_heading_becomes_sentence_with_pause() -> None:
    doc = normalize_text("# Introduction\n\nSome body text.")
    assert doc.is_markdown is True
    assert doc.text == "Introduction.\n\nSome body text."


def test_normalize_heading_with_terminal_punctuation_is_not_double_punctuated() -> None:
    doc = normalize_text("# Introduction!\n\nBody.")
    assert doc.text == "Introduction!\n\nBody."


def test_normalize_bullet_list_items() -> None:
    doc = normalize_text("- first item\n- second item\n- third item")
    assert doc.is_markdown is True
    assert doc.text == "first item.\nsecond item.\nthird item."


def test_normalize_numbered_list_items() -> None:
    doc = normalize_text("1. alpha\n2. beta")
    assert doc.text == "alpha.\nbeta."


def test_normalize_inline_bold_italic_and_code_are_stripped() -> None:
    doc = normalize_text("This is **bold**, *italic*, and `code`.")
    assert doc.text == "This is bold, italic, and code."


def test_normalize_link_keeps_only_label() -> None:
    doc = normalize_text("See [the docs](https://example.com/docs) for more.")
    assert doc.text == "See the docs for more."


def test_normalize_fenced_code_block_kept_verbatim_as_lines() -> None:
    raw = "Intro paragraph.\n\n```\ndef f():\n    if ready:\n        return  1\n```\n\nOutro."
    doc = normalize_text(raw)
    assert "def f():\n    if ready:\n        return  1" in doc.text
    assert "```" not in doc.text


def test_normalize_blockquote_strips_marker() -> None:
    doc = normalize_text("> quoted text\n> more quoted text")
    assert doc.text == "quoted text\nmore quoted text"


def test_normalize_horizontal_rule_is_removed() -> None:
    doc = normalize_text("Above.\n\n---\n\nBelow.")
    assert "---" not in doc.text
    assert "Above." in doc.text
    assert "Below." in doc.text


def test_normalize_empty_input_returns_empty_document() -> None:
    doc = normalize_text("   \n\n  ")
    assert doc.text == ""
    assert doc.is_markdown is False
    assert doc.spans == ()


def test_normalize_source_mapping_round_trips_plain_text() -> None:
    raw = "  Hello world  "
    doc = normalize_text(raw)
    for normalized_index in range(len(doc.text)):
        source_index = doc.map_to_source(normalized_index)
        assert source_index is not None
        assert raw[source_index] == doc.text[normalized_index]


def test_source_mapping_survives_collapsed_whitespace() -> None:
    raw = "Alpha     beta."
    doc = normalize_text(raw)

    beta_index = doc.text.index("beta")
    source_index = doc.map_to_source(beta_index)

    assert source_index == raw.index("beta")


def test_normalize_source_mapping_round_trips_markdown_inline() -> None:
    raw = "This is **bold** text."
    doc = normalize_text(raw)
    # "bold" in the normalized text must map back to "bold" inside the raw **bold** span.
    bold_index = doc.text.index("bold")
    source_index = doc.map_to_source(bold_index)
    assert source_index is not None
    assert raw[source_index : source_index + 4] == "bold"


def test_normalize_text_raises_when_over_limit() -> None:
    raw = "a" * 100_001
    with pytest.raises(SelectionTooLargeError) as exc_info:
        normalize_text(raw, max_chars=100_000)
    assert exc_info.value.actual_length == 100_001
    assert exc_info.value.max_chars == 100_000


def test_normalize_text_accepts_exactly_the_limit() -> None:
    raw = "a" * 100_000
    doc = normalize_text(raw, max_chars=100_000)
    assert doc.text == raw


def test_truncate_text_returns_unchanged_when_within_limit() -> None:
    assert truncate_text("short text", max_chars=100) == "short text"


def test_truncate_text_breaks_at_whitespace_boundary() -> None:
    raw = ("word " * 50) + "overflow"
    truncated = truncate_text(raw, max_chars=len(raw) - 4)
    assert not truncated.endswith("overflo")
    assert len(truncated) < len(raw)


def test_truncate_text_falls_back_to_hard_cut_without_boundary() -> None:
    raw = "a" * 200
    truncated = truncate_text(raw, max_chars=50)
    assert len(truncated) == 50
