"""LLM clients for local providers and hosted OpenAI-compatible APIs.

Providers behind one small interface:
  * OllamaClient            - Ollama's native /api/chat
  * OpenAICompatibleClient  - local servers (e.g. llama.cpp) and Groq's OpenAI-compatible API
Both are synchronous and non-streaming, with a hard timeout, and translate every failure
into a clear domain error. Message contents are never logged.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, Protocol

import httpx

from app.config import get_settings
from app.exceptions import (
    LLMModelNotFoundError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)
_CONNECT_TIMEOUT_SECONDS = 5.0  # fail fast when the server is simply not running


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


class LLMClient(Protocol):
    def chat(self, messages: Sequence[ChatMessage]) -> str: ...


class _HTTPLLMClient:
    unavailable_hint = "The language model server is not reachable. Start it and try again."

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float,
        temperature: float,
        max_tokens: int,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._http = httpx.Client(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=_CONNECT_TIMEOUT_SECONDS),
            transport=transport,
        )

    @staticmethod
    def _wire_messages(messages: Sequence[ChatMessage]) -> list[dict[str, str]]:
        return [{"role": m.role, "content": m.content} for m in messages]

    def _post(self, path: str, payload: dict[str, Any]) -> httpx.Response:
        try:
            return self._http.post(path, json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            logger.warning("LLM server unreachable (%s)", type(exc).__name__)
            raise LLMUnavailableError(self.unavailable_hint) from exc
        except httpx.TimeoutException as exc:
            logger.warning("LLM request timed out")
            raise LLMTimeoutError() from exc
        except httpx.TransportError as exc:
            logger.warning("LLM transport error (%s)", type(exc).__name__)
            raise LLMUnavailableError(self.unavailable_hint) from exc

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMResponseError() from exc
        if not isinstance(data, dict):
            raise LLMResponseError()
        return data

    @staticmethod
    def _require_text(value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise LLMResponseError("The language model returned an empty answer")
        return value.strip()


class OllamaClient(_HTTPLLMClient):
    unavailable_hint = (
        "Cannot reach Ollama. Start it (open the Ollama app or run `ollama serve`) and try again."
    )

    def __init__(self, *, num_ctx: int, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.num_ctx = num_ctx

    def chat(self, messages: Sequence[ChatMessage]) -> str:
        response = self._post(
            "/api/chat",
            {
                "model": self.model,
                "messages": self._wire_messages(messages),
                "stream": False,
                "options": {
                    "temperature": self.temperature,
                    "num_predict": self.max_tokens,  # answer length cap
                    "num_ctx": self.num_ctx,  # context window
                },
            },
        )
        if response.status_code == 404:
            raise LLMModelNotFoundError(
                f"Model '{self.model}' is not installed in Ollama. Run: ollama pull {self.model}"
            )
        if response.status_code != 200:
            logger.warning("Ollama returned HTTP %d", response.status_code)
            raise LLMResponseError(f"Ollama returned an error (HTTP {response.status_code})")
        message = self._json(response).get("message")
        if not isinstance(message, dict):
            raise LLMResponseError()
        return self._require_text(message.get("content"))


class OpenAICompatibleClient(_HTTPLLMClient):
    unavailable_hint = (
        "Cannot reach the local LLM server. Start llama-server (see the README) and try again."
    )

    def __init__(
        self,
        *,
        api_key: str | None = None,
        unavailable_hint: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        if api_key:
            self._http.headers["Authorization"] = f"Bearer {api_key}"
        if unavailable_hint is not None:
            self.unavailable_hint = unavailable_hint

    def chat(self, messages: Sequence[ChatMessage]) -> str:
        response = self._post(
            "/chat/completions",
            {
                "model": self.model,
                "messages": self._wire_messages(messages),
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
                "stream": False,
            },
        )
        if response.status_code == 503:  # llama-server answers 503 while the model is loading
            raise LLMUnavailableError("The LLM server is still loading the model. Wait a moment and retry.")
        if response.status_code != 200:
            logger.warning("LLM server returned HTTP %d", response.status_code)
            raise LLMResponseError(f"The LLM server returned an error (HTTP {response.status_code})")
        choices = self._json(response).get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise LLMResponseError()
        choice = choices[0]
        if choice.get("finish_reason") == "length":
            logger.warning(
                "LLM response reached the configured output token limit (max_tokens=%d)",
                self.max_tokens,
            )
        message = choice.get("message")
        if not isinstance(message, dict):
            raise LLMResponseError()
        return self._require_text(message.get("content"))


@lru_cache
def get_llm_client() -> LLMClient | None:
    """Process-wide singleton (also a FastAPI dependency). None = no LLM (LLM_PROVIDER=none)."""
    settings = get_settings()
    if settings.llm_provider == "none":
        return None
    common = dict(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
    )
    if settings.llm_provider == "ollama":
        return OllamaClient(num_ctx=settings.llm_num_ctx, **common)
    if settings.llm_provider == "groq":
        api_key = settings.llm_api_key.get_secret_value()
        return OpenAICompatibleClient(
            api_key=api_key,
            unavailable_hint="Cannot reach the configured Groq API. Check its URL and network connection.",
            **common,
        )
    return OpenAICompatibleClient(**common)
