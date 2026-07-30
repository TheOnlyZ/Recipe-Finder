from __future__ import annotations

import hashlib
import re
from typing import Any

SEGMENT_SIZE = 200
SEGMENT_OVERLAP = 40

_GUTENBERG_START = re.compile(
    r"\*\*\*\s*START OF (THE PROJECT )?GUTENBERG EBOOK.*?\*\*\*",
    re.IGNORECASE,
)
_GUTENBERG_END = re.compile(
    r"\*\*\*\s*END OF (THE PROJECT )?GUTENBERG EBOOK.*?\*\*\*",
    re.IGNORECASE,
)


def clean_gutenberg_text(raw: str) -> str:
    """Remove Project Gutenberg license boilerplate from raw text.

    Preserves everything between the START and END markers. Returns the
    extracted body with leading and trailing whitespace stripped.
    """
    start_pos = 0
    end_pos = len(raw)
    start = _GUTENBERG_START.search(raw)
    end = _GUTENBERG_END.search(raw)
    if start:
        start_pos = start.end()
    if end:
        end_pos = end.start()
    if start_pos < end_pos:
        raw = raw[start_pos:end_pos]
    return raw.strip()


def number_lines(text: str) -> list[str]:
    """Split text into individual lines preserving original content."""
    return text.split("\n")


def create_segments(
    lines: list[str],
    size: int = SEGMENT_SIZE,
    overlap: int = SEGMENT_OVERLAP,
) -> list[dict[str, Any]]:
    """Split a list of lines into overlapping segments.

    Each segment dict contains:
        start_line: 1-based line number (inclusive)
        end_line:   1-based line number (exclusive, matching Python slice)
        content:    joined text of the segment
        checksum:   SHA-256 hex digest of content for idempotency

    Parameters
    ----------
    lines : list[str]
        The full text split into individual lines.
    size : int
        Target number of lines per segment.
    overlap : int
        Number of lines overlapping between consecutive segments.
    """
    if size <= overlap:
        raise ValueError("size must be greater than overlap")

    segments: list[dict[str, Any]] = []
    step = size - overlap
    start = 0

    while start < len(lines):
        end = min(start + size, len(lines))
        content_lines = lines[start:end]
        content = "\n".join(content_lines)
        segment_hash = hashlib.sha256(content.encode()).hexdigest()
        segments.append({
            "start_line": start + 1,
            "end_line": end,
            "content": content,
            "checksum": segment_hash,
        })
        if end >= len(lines):
            break
        start += step

    return segments
