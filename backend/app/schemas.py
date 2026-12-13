"""Pydantic schemas (request/response contracts)."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.config import get_settings
from app.utils.security import MAX_PASSWORD_BYTES
from app.utils.time import ensure_aware

# SQLite returns naive datetimes. Without this they would be serialised without a "Z" and
# browsers would read them as LOCAL time (wrong by the user's UTC offset).
UtcDateTime = Annotated[datetime, AfterValidator(ensure_aware)]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    database: Literal["ok", "unavailable"]


# ----------------------------- Auth -----------------------------


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes")
        if not any(ch.isalpha() for ch in value):
            raise ValueError("Password must contain at least one letter")
        if not any(ch.isdigit() for ch in value):
            raise ValueError("Password must contain at least one digit")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    # No strength rules on login: only registration enforces them.
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    """Public user representation. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    created_at: UtcDateTime


class TokenResponse(BaseModel):
    """Access token only. The refresh token travels in an HttpOnly cookie."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")


class PasswordRecoveryRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class PasswordRecoveryResponse(BaseModel):
    message: str = "If an account exists for that email, password reset instructions have been sent"


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes")
        if not any(ch.isalpha() for ch in value):
            raise ValueError("Password must contain at least one letter")
        if not any(ch.isdigit() for ch in value):
            raise ValueError("Password must contain at least one digit")
        return value


class PasswordResetResponse(BaseModel):
    message: str = "Password has been reset"


class GuestSessionResponse(BaseModel):
    guest_session_id: str
    expires_in: int


# ----------------------------- Documents -----------------------------


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    status: Literal["processing", "ready", "failed"]
    error_message: str | None
    created_at: UtcDateTime


# ----------------------------- Chats -----------------------------

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class ChatCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = _CONTROL_CHARS.sub("", value).strip()
        return value or None


class ChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: UtcDateTime
    updated_at: UtcDateTime


class ChatRenameRequest(BaseModel):
    title: str = Field(max_length=100)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = _CONTROL_CHARS.sub("", value).strip()
        if not value:
            raise ValueError("The title must not be empty")
        return value


class ChatSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: UtcDateTime
    updated_at: UtcDateTime
    message_count: int
    last_message_at: UtcDateTime | None


class ChatListResponse(BaseModel):
    items: list[ChatSummary]
    total: int
    limit: int
    offset: int


class AskRequest(BaseModel):
    """The user's question. Length is capped (MAX_QUESTION_CHARS) to bound prompt size."""

    content: str

    @field_validator("content")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = _CONTROL_CHARS.sub("", value).strip()
        if not value:
            raise ValueError("The question must not be empty")
        limit = get_settings().max_question_chars
        if len(value) > limit:
            raise ValueError(f"The question is too long (maximum is {limit} characters)")
        return value


class SourceReference(BaseModel):
    ref: int = Field(description="The [n] number used in the answer text")
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    snippet: str
    relevance: float = Field(description="Cosine similarity between question and passage (higher = closer)")


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: Literal["user", "assistant"]
    content: str
    sources: list[SourceReference] = []
    created_at: UtcDateTime

    @field_validator("sources", mode="before")
    @classmethod
    def none_to_empty(cls, value: object) -> object:
        return [] if value is None else value


class ChatDetailResponse(BaseModel):
    id: str
    title: str
    created_at: UtcDateTime
    updated_at: UtcDateTime
    message_count: int = Field(description="Total messages in the chat (not just this page)")
    limit: int
    offset: int
    messages: list[MessageResponse]


class AskResponse(BaseModel):
    chat_id: str
    chat_title: str = Field(description="Current title (set automatically after the first question)")
    found_in_documents: bool = Field(
        description="False when the answer is the fixed 'cannot answer from your documents' message"
    )
    user_message: MessageResponse
    assistant_message: MessageResponse
