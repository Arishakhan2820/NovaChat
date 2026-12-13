"""Domain errors. Services raise these; one handler in main.py turns them into HTTP responses.

Messages are deliberately generic so responses never leak whether an email exists
or which part of a credential was wrong.
"""


class AppError(Exception):
    status_code: int = 500
    default_detail: str = "Internal server error"

    def __init__(self, detail: str | None = None, headers: dict[str, str] | None = None) -> None:
        self.detail = detail or self.default_detail
        self.headers = headers
        super().__init__(self.detail)


class EmailAlreadyRegisteredError(AppError):
    status_code = 409
    default_detail = "Email is already registered"


class InvalidCredentialsError(AppError):
    status_code = 401
    default_detail = "Invalid email or password"

    def __init__(self) -> None:
        super().__init__(headers={"WWW-Authenticate": "Bearer"})


class InvalidTokenError(AppError):
    status_code = 401
    default_detail = "Invalid or expired token"

    def __init__(self) -> None:
        super().__init__(headers={"WWW-Authenticate": "Bearer"})


class TooManyRequestsError(AppError):
    status_code = 429
    default_detail = "Too many requests. Please try again later."

    def __init__(self, retry_after: int, detail: str | None = None) -> None:
        super().__init__(detail, headers={"Retry-After": str(max(1, retry_after))})


class AccountLockedError(TooManyRequestsError):
    default_detail = "Too many failed login attempts. Please try again later."


class InvalidResetTokenError(AppError):
    status_code = 400
    default_detail = "Invalid or expired password reset token"


class EmailDeliveryError(AppError):
    status_code = 503
    default_detail = "Password recovery is temporarily unavailable"


# ----------------------------- Documents (Phase 3) -----------------------------


class DocumentNotFoundError(AppError):
    """Also used when the document exists but belongs to someone else (no enumeration)."""

    status_code = 404
    default_detail = "Document not found"


class UnsupportedFileTypeError(AppError):
    status_code = 415
    default_detail = "Only PDF files are supported"


class FileTooLargeError(AppError):
    status_code = 413
    default_detail = "File is too large"


class LengthRequiredError(AppError):
    status_code = 411
    default_detail = "Content-Length header is required for uploads"


class InvalidPdfError(AppError):
    """The file is a PDF-looking upload we cannot use (corrupt, encrypted, scanned, empty...)."""

    status_code = 422
    default_detail = "The PDF could not be processed"


class DocumentQuotaExceededError(AppError):
    status_code = 403
    default_detail = "Document limit reached. Delete a document before uploading another."


class ProcessingFailedError(AppError):
    """Server-side failure (embedding model, vector store). The user can retry."""

    status_code = 503
    default_detail = "Document processing is temporarily unavailable. Please try again."


# ----------------------------- Chats and LLM (Phase 4) -----------------------------


class ChatNotFoundError(AppError):
    """Also used when the chat belongs to someone else (no enumeration)."""

    status_code = 404
    default_detail = "Chat not found"


class LLMError(AppError):
    status_code = 502
    default_detail = "The language model failed to answer"


class LLMUnavailableError(LLMError):
    status_code = 503
    default_detail = "The language model server is not reachable"


class LLMModelNotFoundError(LLMError):
    status_code = 503
    default_detail = "The configured language model is not installed"


class LLMTimeoutError(LLMError):
    status_code = 504
    default_detail = (
        "The language model took too long to answer. Try a shorter question, "
        "or use a smaller model / a longer LLM_TIMEOUT_SECONDS"
    )


class LLMResponseError(LLMError):
    status_code = 502
    default_detail = "The language model returned an invalid response"


class ChatQuotaExceededError(AppError):
    status_code = 403
    default_detail = "Chat limit reached. Delete a chat before creating another."


class ChatFullError(AppError):
    status_code = 403
    default_detail = "This chat has reached its message limit. Start a new chat."
