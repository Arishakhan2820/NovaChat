"""Upload validation helpers.

Rule: never trust the client. Filename, extension and Content-Type are all
attacker-controlled, so they are only *checked* here; the real decision also
looks at the file's bytes (signature) and finally at whether pypdf can parse it.
The client's filename is never used to build a filesystem path.
"""

import re
import unicodedata

from app.exceptions import UnsupportedFileTypeError

PDF_SIGNATURE = b"%PDF-"
ALLOWED_MIME_TYPES = frozenset({"application/pdf", "application/x-pdf"})
MAX_FILENAME_LENGTH = 150
_DEFAULT_FILENAME = "document.pdf"


def sanitize_filename(raw: str | None) -> str:
    """Return a safe *display* name: no path parts, no control chars, bounded length."""
    if not raw:
        return _DEFAULT_FILENAME
    name = unicodedata.normalize("NFC", raw)
    name = re.split(r"[\\/]", name)[-1]  # drop any directory part ("../../x.pdf" -> "x.pdf")
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")  # control chars
    name = re.sub(r"\s+", " ", name).strip().lstrip(".")
    if not name or name.lower() == "pdf":  # nothing left but an extension
        return _DEFAULT_FILENAME
    if len(name) > MAX_FILENAME_LENGTH:
        stem, dot, ext = name.rpartition(".")
        keep = MAX_FILENAME_LENGTH - len(ext) - 1
        name = f"{stem[:keep]}.{ext}" if dot and keep > 0 else name[:MAX_FILENAME_LENGTH]
    return name


def validate_upload_metadata(filename: str | None, content_type: str | None) -> str:
    """Check extension and MIME type (first, cheap line of defence). Returns the safe name."""
    if not filename or not filename.strip():
        raise UnsupportedFileTypeError("A filename ending in .pdf is required")
    safe_name = sanitize_filename(filename)
    if not safe_name.lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only files with a .pdf extension are accepted")
    mime = (content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME_TYPES:
        raise UnsupportedFileTypeError("Only the application/pdf content type is accepted")
    return safe_name


def has_pdf_signature(head: bytes) -> bool:
    """Real PDFs start with '%PDF-'. Catches renamed .exe/.txt/.zip files."""
    return head.startswith(PDF_SIGNATURE)
