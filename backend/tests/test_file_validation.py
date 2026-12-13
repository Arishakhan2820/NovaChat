import pytest

from app.exceptions import UnsupportedFileTypeError
from app.utils.file_validation import (
    MAX_FILENAME_LENGTH,
    has_pdf_signature,
    sanitize_filename,
    validate_upload_metadata,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("report.pdf", "report.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("..\\..\\windows\\evil.pdf", "evil.pdf"),
        ("/abs/path/file.pdf", "file.pdf"),
        ("  spaced   name .pdf", "spaced name .pdf"),
        (".hidden.pdf", "hidden.pdf"),
        ("bad\x00name\n.pdf", "badname.pdf"),
        ("", "document.pdf"),
        (None, "document.pdf"),
        (".pdf", "document.pdf"),
        ("اردو کتاب.pdf", "اردو کتاب.pdf"),
    ],
)
def test_sanitize_filename(raw: str | None, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_sanitize_filename_truncates_but_keeps_extension() -> None:
    name = sanitize_filename("a" * 400 + ".pdf")
    assert len(name) <= MAX_FILENAME_LENGTH
    assert name.endswith(".pdf")


def test_valid_metadata_accepted() -> None:
    assert validate_upload_metadata("Notes.PDF", "application/pdf") == "Notes.PDF"
    assert validate_upload_metadata("a.pdf", "application/pdf; charset=binary") == "a.pdf"


@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("notes.txt", "application/pdf"),
        ("notes.pdf.exe", "application/pdf"),
        ("notes.pdf", "text/plain"),
        ("notes.pdf", "application/octet-stream"),
        ("notes.pdf", None),
        (None, "application/pdf"),
    ],
)
def test_invalid_metadata_rejected(filename: str | None, content_type: str | None) -> None:
    with pytest.raises(UnsupportedFileTypeError):
        validate_upload_metadata(filename, content_type)


def test_pdf_signature() -> None:
    assert has_pdf_signature(b"%PDF-1.7\n...")
    assert not has_pdf_signature(b"MZ\x90\x00")  # Windows executable
    assert not has_pdf_signature(b"PK\x03\x04")  # zip
    assert not has_pdf_signature(b" %PDF-1.4")  # leading junk
    assert not has_pdf_signature(b"")
