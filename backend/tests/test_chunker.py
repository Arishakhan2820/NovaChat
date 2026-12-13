import pytest

from app.utils.chunker import chunk_pages, normalize_text, split_text
from app.utils.pdf_parser import PageText

SENTENCE = "The quick brown fox jumps over the lazy dog. "


def test_short_text_is_one_chunk() -> None:
    assert split_text("Hello world, this is short.", 800, 100) == ["Hello world, this is short."]


def test_chunks_never_exceed_size() -> None:
    chunks = split_text(SENTENCE * 200, 800, 100)
    assert len(chunks) > 5
    assert all(0 < len(c) <= 800 for c in chunks)


def test_consecutive_chunks_overlap() -> None:
    text = " ".join(f"word{i}" for i in range(600))
    chunks = split_text(text, 800, 100)
    for current, following in zip(chunks, chunks[1:]):
        tail = current[-100:]
        head_words = following.split()[:3]
        assert any(w in tail for w in head_words), "next chunk should start inside the previous one"


def test_no_text_is_lost() -> None:
    text = " ".join(f"w{i}" for i in range(1000))
    joined = " ".join(split_text(text, 800, 100))
    assert all(f"w{i} " in joined + " " for i in range(1000))


def test_prefers_paragraph_boundaries() -> None:
    para = ("A" * 500) + "\n\n" + ("B" * 500)
    first = split_text(para, 800, 0)[0]
    assert first == "A" * 500


def test_text_without_any_whitespace_still_terminates() -> None:
    chunks = split_text("x" * 5000, 800, 100)
    assert all(len(c) <= 800 for c in chunks)
    assert sum(len(c) for c in chunks) >= 5000


def test_empty_and_whitespace_only_give_no_chunks() -> None:
    assert split_text("", 800, 100) == []
    assert split_text("   \n\n\t  ", 800, 100) == []


def test_invalid_parameters_rejected() -> None:
    with pytest.raises(ValueError):
        split_text("abc", 100, 100)
    with pytest.raises(ValueError):
        split_text("abc", 0, 0)


def test_normalize_text() -> None:
    assert normalize_text("a \t b\r\n\r\n\r\n\r\nc\x00") == "a b\n\nc"


def test_chunk_pages_keeps_page_numbers_and_sequential_indexes() -> None:
    pages = [
        PageText(1, SENTENCE * 40),
        PageText(2, "Short but long enough page two text."),
        PageText(5, SENTENCE * 40),
    ]
    chunks = chunk_pages(pages, 800, 100)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert {c.page_number for c in chunks} == {1, 2, 5}
    # chunks of one page are contiguous and never mix pages
    page_sequence = [c.page_number for c in chunks]
    assert page_sequence == sorted(page_sequence)
    assert all(c.text.strip() == c.text and c.text for c in chunks)


def test_tiny_fragments_are_dropped() -> None:
    assert chunk_pages([PageText(1, "12"), PageText(2, "A real sentence of text.")], 800, 100)[0].page_number == 2
