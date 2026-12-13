"""PDF text extraction with pypdf.

Every failure mode maps to an InvalidPdfError with a clear, user-safe message.
We never put document text or raw parser errors into messages or logs.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from app.exceptions import InvalidPdfError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PageText:
    page_number: int  # 1-based, as shown in PDF viewers
    text: str


@dataclass(frozen=True)
class ParsedPdf:
    page_count: int
    pages: list[PageText]  # only pages that contain text


def parse_pdf(path: Path, *, max_pages: int, max_chars: int) -> ParsedPdf:
    try:
        reader = PdfReader(str(path))
    except Exception as exc:  # pypdf raises many types on hostile input; all mean "unreadable"
        logger.info("PDF rejected: unreadable (%s)", type(exc).__name__)
        raise InvalidPdfError("The PDF is corrupted or not a valid PDF file") from exc

    if reader.is_encrypted:
        _unlock_or_reject(reader)

    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise InvalidPdfError("The PDF is corrupted or not a valid PDF file") from exc

    if page_count == 0:
        raise InvalidPdfError("The PDF has no pages")
    if page_count > max_pages:
        raise InvalidPdfError(f"The PDF has too many pages (maximum is {max_pages})")

    pages: list[PageText] = []
    total_chars = 0
    failed_pages = 0
    for index in range(page_count):
        try:
            text = (reader.pages[index].extract_text() or "").strip()
        except Exception as exc:  # one bad page should not sink the whole document
            failed_pages += 1
            logger.info("Page %d unreadable (%s)", index + 1, type(exc).__name__)
            continue
        if not text:
            continue
        total_chars += len(text)
        if total_chars > max_chars:  # guards against text "bombs" inside small files
            raise InvalidPdfError("The PDF contains too much text to process")
        pages.append(PageText(page_number=index + 1, text=text))

    if not pages:
        if failed_pages == page_count:
            raise InvalidPdfError("The PDF is corrupted and its text could not be read")
        raise InvalidPdfError(
            "The PDF has no extractable text. It may be a scanned document (images only); "
            "OCR is not supported"
        )
    return ParsedPdf(page_count=page_count, pages=pages)


def _unlock_or_reject(reader: PdfReader) -> None:
    """Many PDFs are 'encrypted' only to restrict printing and open with an empty password.
    Those are fine. Truly password-protected files are rejected."""
    try:
        unlocked = reader.decrypt("") != 0
    except Exception as exc:  # e.g. missing crypto backend or malformed encryption dict
        logger.info("PDF decryption failed (%s)", type(exc).__name__)
        unlocked = False
    if not unlocked:
        raise InvalidPdfError("The PDF is password-protected. Remove the password and try again")
