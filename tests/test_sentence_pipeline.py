from __future__ import annotations

from read_selection.application.sentence_pipeline import segment_text


def test_basic_segmentation() -> None:
    doc = segment_text("Hello world. This is a test. Done.")
    assert len(doc.sentences) == 3
    assert doc.sentences[0].text == "Hello world."
    assert doc.sentences[1].text == "This is a test."
    assert doc.sentences[2].text == "Done."


def test_empty_text() -> None:
    doc = segment_text("")
    assert len(doc.sentences) == 0


def test_whitespace_only() -> None:
    doc = segment_text("   ")
    assert len(doc.sentences) == 0


def test_single_sentence() -> None:
    doc = segment_text("Just one sentence.")
    assert len(doc.sentences) == 1
    assert doc.sentences[0].text == "Just one sentence."


def test_question_and_exclamation() -> None:
    doc = segment_text("Is this working? Yes it is! Great.")
    assert len(doc.sentences) == 3


def test_sentence_indices_are_sequential() -> None:
    doc = segment_text("First. Second. Third.")
    indices = [s.index for s in doc.sentences]
    assert indices == list(range(len(doc.sentences)))


def test_deterministic() -> None:
    text = "A quick brown fox. Jumps over the lazy dog."
    doc1 = segment_text(text)
    doc2 = segment_text(text)
    assert len(doc1.sentences) == len(doc2.sentences)
    for s1, s2 in zip(doc1.sentences, doc2.sentences, strict=True):
        assert s1.text == s2.text
