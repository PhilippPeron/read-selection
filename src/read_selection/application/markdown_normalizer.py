from __future__ import annotations

import re

from ..domain.models import (
    SELECTION_MAX_CHARS,
    NormalizedDocument,
    SelectionTooLargeError,
    SourceSpan,
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(\S.*)$")
_BULLET_RE = re.compile(r"^(\s*)[-*+][ \t]+(\S.*)$")
_NUMBERED_RE = re.compile(r"^(\s*)\d+[.)][ \t]+(\S.*)$")
_FENCE_RE = re.compile(r"^```")
_HRULE_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_BLOCKQUOTE_RE = re.compile(r"^(\s*)>[ \t]?(.*)$")

_SENTENCE_END_CHARS = frozenset({".", "!", "?", ":", '"', "'", "\u2026"})

_MARKDOWN_HINTS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?m)^#{1,6}[ \t]+\S"),
    re.compile(r"(?m)^\s*[-*+][ \t]+\S"),
    re.compile(r"(?m)^\s*\d+[.)][ \t]+\S"),
    re.compile(r"(?m)^\s*>[ \t]?\S"),
    re.compile(r"\[[^\]\n]+\]\([^)\n]+\)"),
    re.compile(r"```"),
    re.compile(r"(?<![\w`])`[^`\n]+`(?![\w`])"),
    re.compile(r"(?<!\w)\*\*[^*\n]+\*\*(?!\w)"),
    re.compile(r"(?<!\w)__[^_\n]+__(?!\w)"),
    re.compile(r"(?m)^\s*([-*_])(?:\s*\1){2,}\s*$"),
)

_INLINE_RE = re.compile(
    r"\[(?P<link_label>[^\]\n]+)\]\((?P<link_url>[^)\n]+)\)"
    r"|`(?P<code>[^`\n]+)`"
    r"|\*\*(?P<bold>[^*\n]+)\*\*"
    r"|__(?P<bold2>[^_\n]+)__"
    r"|(?<![\w*])\*(?P<italic>[^*\n]+)\*(?![\w*])"
    r"|(?<![\w_])_(?P<italic2>[^_\n]+)_(?![\w_])"
)


def looks_like_markdown(text: str) -> bool:
    """Conservative Markdown detection: require a clear structural/formatting marker.

    Intentionally strict so ordinary punctuation (contractions, asterisks in casual
    prose, etc.) is not misclassified as Markdown and stripped.
    """
    return any(pattern.search(text) for pattern in _MARKDOWN_HINTS)


class _Builder:
    """Accumulates normalized output text alongside a per-character source mapping."""

    def __init__(self) -> None:
        self._out: list[str] = []
        self._map: list[int] = []

    def append(self, text: str, source_start: int) -> None:
        """Append `text`, mapping character i to source_start + i (1:1 provenance)."""
        for offset, ch in enumerate(text):
            self._out.append(ch)
            self._map.append(source_start + offset)

    def append_mapped(self, text: str, source_indices: list[int]) -> None:
        if len(text) != len(source_indices):
            raise ValueError("Text and source mapping must have equal lengths")
        self._out.extend(text)
        self._map.extend(source_indices)

    def append_synthetic(self, text: str) -> None:
        """Append text with no source provenance (e.g. an inserted pause)."""
        for ch in text:
            self._out.append(ch)
            self._map.append(-1)

    def strip_edges(self, chars: str) -> None:
        """Trim leading/trailing characters found in `chars`, keeping map aligned."""
        while self._out and self._out[0] in chars:
            self._out.pop(0)
            self._map.pop(0)
        while self._out and self._out[-1] in chars:
            self._out.pop()
            self._map.pop()

    def ends_with_double_newline(self) -> bool:
        return len(self._out) >= 2 and self._out[-1] == "\n" and self._out[-2] == "\n"

    def ends_with_sentence_punctuation(self) -> bool:
        index = len(self._out)
        while index > 0 and self._out[index - 1] in ("\n", " "):
            index -= 1
        if index == 0:
            return True
        return self._out[index - 1] in _SENTENCE_END_CHARS

    def build(self, raw_text: str, is_markdown: bool) -> NormalizedDocument:
        text = "".join(self._out)
        spans = _compress_spans(self._map)
        return NormalizedDocument(
            text=text, raw_text=raw_text, is_markdown=is_markdown, spans=spans
        )


def _compress_spans(mapping: list[int]) -> tuple[SourceSpan, ...]:
    spans: list[SourceSpan] = []
    start_norm = 0
    length = len(mapping)
    while start_norm < length:
        source = mapping[start_norm]
        if source < 0:
            start_norm += 1
            continue
        end_norm = start_norm + 1
        while end_norm < length and mapping[end_norm] == source + (end_norm - start_norm):
            end_norm += 1
        spans.append(
            SourceSpan(
                normalized_start=start_norm,
                normalized_end=end_norm,
                source_start=source,
                source_end=source + (end_norm - start_norm),
            )
        )
        start_norm = end_norm
    return tuple(spans)


def _normalize_whitespace(raw_text: str) -> tuple[str, list[int]]:
    """Normalize prose whitespace while preserving fenced-code layout.

    Returns the cleaned text plus a same-length mapping of output index -> source index.
    """
    output: list[str] = []
    mapping: list[int] = []
    source_cursor = 0
    in_fence = False

    for raw_line in raw_text.splitlines(keepends=True):
        body = raw_line.rstrip("\r\n")
        line_ending = raw_line[len(body) :]
        is_fence = _FENCE_RE.match(body.strip()) is not None
        preserve_spacing = in_fence and not is_fence

        if preserve_spacing:
            for offset, ch in enumerate(body):
                if not _CONTROL_CHARS_RE.match(ch):
                    output.append(ch)
                    mapping.append(source_cursor + offset)
        else:
            index = 0
            while index < len(body):
                ch = body[index]
                if _CONTROL_CHARS_RE.match(ch):
                    index += 1
                    continue
                if ch in (" ", "\t"):
                    run_end = index + 1
                    while run_end < len(body) and body[run_end] in (" ", "\t"):
                        run_end += 1
                    output.append(" ")
                    mapping.append(source_cursor + index)
                    index = run_end
                    continue
                output.append(ch)
                mapping.append(source_cursor + index)
                index += 1

        if line_ending:
            newline_source = source_cursor + len(body)
            if preserve_spacing or len(output) < 2 or output[-2:] != ["\n", "\n"]:
                output.append("\n")
                mapping.append(newline_source)

        if is_fence:
            in_fence = not in_fence
        source_cursor += len(raw_line)

    if source_cursor < len(raw_text):
        for offset, ch in enumerate(raw_text[source_cursor:]):
            if not _CONTROL_CHARS_RE.match(ch):
                output.append(ch)
                mapping.append(source_cursor + offset)

    joined = "".join(output)
    text = joined.strip()
    leading_stripped = len(joined) - len(joined.lstrip())
    stripped_map = mapping[leading_stripped : leading_stripped + len(text)]
    return text, stripped_map


def _apply_inline(builder: _Builder, line: str, line_source: list[int]) -> None:
    """Strip inline Markdown markers from one line, preserving source provenance."""
    cursor = 0
    for match in _INLINE_RE.finditer(line):
        if match.start() > cursor:
            _append_slice(builder, line, line_source, cursor, match.start())
        group_name, kept_text = _first_named_group(match)
        start_in_match = match.start(group_name)
        end_in_match = start_in_match + len(kept_text)
        _append_slice(builder, line, line_source, start_in_match, end_in_match)
        cursor = match.end()
    if cursor < len(line):
        _append_slice(builder, line, line_source, cursor, len(line))


def _first_named_group(match: re.Match[str]) -> tuple[str, str]:
    for name, value in match.groupdict().items():
        if value is not None and name != "link_url":
            return name, value
    raise AssertionError("Inline Markdown regex matched without a capturing alternative")


def _append_slice(
    builder: _Builder, line: str, line_source: list[int], start: int, end: int
) -> None:
    if start >= end:
        return
    builder.append_mapped(line[start:end], line_source[start:end])


def _pause_suffix(builder: _Builder) -> str:
    return "" if builder.ends_with_sentence_punctuation() else "."


def _strip_markdown_structure(text: str, source_map: list[int]) -> _Builder:
    builder = _Builder()
    lines = text.split("\n")

    line_starts: list[int] = []
    cursor = 0
    for line in lines:
        line_starts.append(cursor)
        cursor += len(line) + 1

    in_fence = False
    for line_index, line in enumerate(lines):
        line_source = source_map[line_starts[line_index] : line_starts[line_index] + len(line)]

        if _FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            continue

        if in_fence:
            if line:
                builder.append_mapped(line, line_source)
            builder.append_synthetic("\n")
            continue

        if not line.strip():
            if not builder.ends_with_double_newline():
                builder.append_synthetic("\n")
            continue

        if _HRULE_RE.match(line):
            continue

        heading_match = _HEADING_RE.match(line)
        if heading_match:
            body = heading_match.group(2)
            body_start = heading_match.start(2)
            _append_slice(builder, line, line_source, body_start, body_start + len(body))
            builder.append_synthetic(_pause_suffix(builder) + "\n\n")
            continue

        bullet_match = _BULLET_RE.match(line) or _NUMBERED_RE.match(line)
        if bullet_match:
            body = bullet_match.group(2)
            body_start = bullet_match.start(2)
            _apply_inline(builder, body, line_source[body_start : body_start + len(body)])
            builder.append_synthetic(_pause_suffix(builder) + "\n")
            continue

        quote_match = _BLOCKQUOTE_RE.match(line)
        if quote_match:
            body = quote_match.group(2)
            body_start = quote_match.start(2)
            _apply_inline(builder, body, line_source[body_start : body_start + len(body)])
            builder.append_synthetic("\n")
            continue

        _apply_inline(builder, line, line_source)
        builder.append_synthetic("\n")

    return builder


def truncate_text(raw_text: str, max_chars: int = SELECTION_MAX_CHARS) -> str:
    """Truncate at the last whitespace boundary at or before max_chars, if any."""
    if len(raw_text) <= max_chars:
        return raw_text
    window = raw_text[:max_chars]
    boundary = max(window.rfind(" "), window.rfind("\n"))
    if boundary > max_chars // 2:
        return window[:boundary]
    return window


def normalize_text(raw_text: str, max_chars: int = SELECTION_MAX_CHARS) -> NormalizedDocument:
    """Normalize raw selected text: control/whitespace cleanup plus Markdown removal.

    Raises SelectionTooLargeError if raw_text exceeds max_chars; callers should offer
    truncate/cancel and retry with truncate_text() output.
    """
    if len(raw_text) > max_chars:
        raise SelectionTooLargeError(actual_length=len(raw_text), max_chars=max_chars)

    cleaned, source_map = _normalize_whitespace(raw_text)
    if not cleaned:
        return NormalizedDocument(text="", raw_text=raw_text, is_markdown=False, spans=())

    is_markdown = looks_like_markdown(cleaned)
    if not is_markdown:
        return NormalizedDocument(
            text=cleaned,
            raw_text=raw_text,
            is_markdown=False,
            spans=_compress_spans(source_map),
        )

    builder = _strip_markdown_structure(cleaned, source_map)
    builder.strip_edges("\n")
    return builder.build(raw_text, is_markdown=True)
