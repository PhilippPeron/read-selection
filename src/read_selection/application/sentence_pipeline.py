from __future__ import annotations

import re

from ..domain.models import Sentence, TextDocument

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|(?<=[.!?])$")


def segment_text(text: str) -> TextDocument:
    """Deterministically split text into sentences."""
    raw = text.strip()
    if not raw:
        return TextDocument(sentences=(), raw_text=raw)

    parts = _SENTENCE_END.split(raw)
    sentences = tuple(
        Sentence(index=i, text=stripped)
        for i, stripped in enumerate(part.strip() for part in parts if part.strip())
    )
    return TextDocument(sentences=sentences, raw_text=raw)
