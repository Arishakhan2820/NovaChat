"""Split page text into overlapping chunks.

Chunks never cross page boundaries, so every chunk has exactly one page number
(needed for accurate source citations). Cuts prefer paragraph > line > sentence >
word boundaries so chunks read naturally; hard cuts only happen for text with no
whitespace at all. `chunk_index` is sequential across the whole document.
"""

import re
from dataclasses import dataclass
from collections.abc import Sequence

from app.utils.pdf_parser import PageText

MIN_CHUNK_CHARS = 20  # skip fragments such as lone page numbers
_BREAKS = ("\n\n", "\n", ". ", "? ", "! ", " ")


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    page_number: int
    text: str


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split one text into chunks of at most `chunk_size` chars with `overlap` chars shared."""
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("chunk_size must be > 0 and 0 <= overlap < chunk_size")

    text = normalize_text(text)
    chunks: list[str] = []
    start, length = 0, len(text)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            end = _best_break(text, start, end, chunk_size)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        next_start = max(end - overlap, start + 1)  # always make progress
        # Start the next chunk at a word boundary instead of mid-word.
        gap = text.find(" ", next_start, end)
        if overlap and gap != -1:
            next_start = gap + 1
        start = next_start
    return chunks


def _best_break(text: str, start: int, end: int, chunk_size: int) -> int:
    """Pick the best cut point in the second half of the window."""
    window_start = start + chunk_size // 2
    for sep in _BREAKS:
        idx = text.rfind(sep, window_start, end)
        if idx != -1:
            return idx + len(sep)
    return end


def chunk_pages(pages: Sequence[PageText], chunk_size: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        for piece in split_text(page.text, chunk_size, overlap):
            if len(piece) < MIN_CHUNK_CHARS:
                continue
            chunks.append(Chunk(chunk_index=len(chunks), page_number=page.page_number, text=piece))
    return chunks
