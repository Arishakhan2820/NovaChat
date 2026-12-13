from pathlib import Path

import pytest

from app.exceptions import InvalidPdfError
from app.utils.pdf_parser import parse_pdf
from tests.pdf_factory import make_blank_pdf, make_encrypted_pdf, make_pdf


def _write(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "file.pdf"
    path.write_bytes(data)
    return path


def parse(path: Path, max_pages: int = 100, max_chars: int = 1_000_000):  # type: ignore[no-untyped-def]
    return parse_pdf(path, max_pages=max_pages, max_chars=max_chars)


def test_extracts_text_per_page_with_page_numbers(tmp_path: Path) -> None:
    pdf = make_pdf(["Alpha page text here", "Bravo page text here", "Charlie page text here"])
    parsed = parse(_write(tmp_path, pdf))
    assert parsed.page_count == 3
    assert [p.page_number for p in parsed.pages] == [1, 2, 3]
    assert "Bravo" in parsed.pages[1].text


def test_blank_pages_are_skipped_but_counted(tmp_path: Path) -> None:
    parsed = parse(_write(tmp_path, make_pdf(["Only first page has text", ""])))
    assert parsed.page_count == 2
    assert [p.page_number for p in parsed.pages] == [1]


def test_scanned_pdf_without_text_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InvalidPdfError, match="scanned"):
        parse(_write(tmp_path, make_blank_pdf(2)))


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"%PDF-1.4\nthis is not really a pdf",
        b"%PDF-1.4\n" + b"\x00\xff" * 200,
        make_pdf(["Some text that will be cut"])[:120],  # truncated file
    ],
    ids=["empty", "junk-body", "binary-junk", "truncated"],
)
def test_corrupted_pdfs_are_rejected(tmp_path: Path, data: bytes) -> None:
    with pytest.raises(InvalidPdfError):
        parse(_write(tmp_path, data))


def test_password_protected_pdf_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InvalidPdfError, match="password"):
        parse(_write(tmp_path, make_encrypted_pdf(user_password="s3cret")))


def test_owner_password_only_pdf_is_not_a_user_password_block(tmp_path: Path) -> None:
    # Empty user password: opens fine. (No text -> rejected as scanned, NOT as password-protected.)
    with pytest.raises(InvalidPdfError, match="scanned"):
        parse(_write(tmp_path, make_encrypted_pdf(user_password="")))


def test_too_many_pages_rejected(tmp_path: Path) -> None:
    pdf = make_pdf([f"page number {i} with enough words" for i in range(5)])
    with pytest.raises(InvalidPdfError, match="too many pages"):
        parse(_write(tmp_path, pdf), max_pages=3)


def test_too_much_text_rejected(tmp_path: Path) -> None:
    pdf = make_pdf(["word " * 200])
    with pytest.raises(InvalidPdfError, match="too much text"):
        parse(_write(tmp_path, pdf), max_chars=100)
