"""CSV input materialisation for tests that need a real file on disk."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

HEADER_LINE = "campaign_id,date,impressions,clicks,spend,conversions"


def write_csv(path: Path, rows: Iterable[str], header: bool = True) -> Path:
    """Writes ``rows`` as LF-terminated CSV, prefixed by the input header by default."""
    lines = [HEADER_LINE, *rows] if header else list(rows)
    text = "\n".join(lines)
    if text:
        text += "\n"
    path.write_bytes(text.encode())
    return path
