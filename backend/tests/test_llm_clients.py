import json
import logging

import httpx
import pytest

from app.exceptions import (
    LLMModelNotFoundError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.ml.llm import ChatMessage, OllamaClient, OpenAICompatibleClient

MESSAGES = [ChatMessage("system", "be brief"), ChatMessage("user", "hello")]


def make(cls, handler, **extra):  # type: ignore[no-untyped-def]
    base = "http://llm.test" if cls is OllamaClient else "http://llm.test/v1"
    return cls(
        base_url=base, model="m1", timeout_seconds=30, temperature=0.1, max_tokens=64,
        transport=httpx.MockTransport(handler), **extra,
    )


def ollama(handler):  # type: ignore[no-untyped-def]
    return make(OllamaClient, handler, num_ctx=2048)


def openai(handler, **extra):  # type: ignore[no-untyped-def]
    return make(OpenAICompatibleClient, handler, **extra)


# ----------------------------- Ollama -----------------------------


def test_ollama_success_and_payload() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(request.url), json.loads(request.content)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": " Hi there "}, "done": True})

    assert ollama(handler).chat(MESSAGES) == "Hi there"
    assert seen["url"] == "http://llm.test/api/chat"
    body = seen["body"]
    assert body["model"] == "m1" and body["stream"] is False
    assert body["options"] == {"temperature": 0.1, "num_predict": 64, "num_ctx": 2048}
    assert body["messages"] == [{"role": "system", "content": "be brief"}, {"role": "user", "content": "hello"}]


def test_ollama_model_missing_tells_how_to_fix_it() -> None:
    client = ollama(lambda r: httpx.Response(404, json={"error": "model 'm1' not found"}))
    with pytest.raises(LLMModelNotFoundError) as exc:
        client.chat(MESSAGES)
    assert "ollama pull m1" in exc.value.detail


def test_ollama_not_running() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMUnavailableError) as exc:
        ollama(handler).chat(MESSAGES)
    assert "ollama serve" in exc.value.detail
    assert exc.value.status_code == 503


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json=[1, 2]),
        httpx.Response(200, json={"message": "oops"}),
        httpx.Response(200, json={"message": {"content": "   "}}),
        httpx.Response(500, text="boom"),
    ],
    ids=["not-json", "not-object", "bad-message", "empty-answer", "http-500"],
)
def test_ollama_bad_responses(response: httpx.Response) -> None:
    with pytest.raises(LLMResponseError):
        ollama(lambda r: response).chat(MESSAGES)


def test_ollama_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMTimeoutError) as exc:
        ollama(handler).chat(MESSAGES)
    assert exc.value.status_code == 504


# ----------------------------- OpenAI-compatible (llama.cpp) -----------------------------


def test_openai_compatible_success_and_payload() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(request.url), json.loads(request.content)
        seen["authorization"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "Answer [1]"}}]})

    assert openai(handler).chat(MESSAGES) == "Answer [1]"
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["authorization"] is None
    assert seen["body"]["max_tokens"] == 64 and seen["body"]["temperature"] == 0.1
    assert seen["body"]["stream"] is False and seen["body"]["model"] == "m1"


def test_openai_compatible_logs_when_response_hits_output_limit(caplog: pytest.LogCaptureFixture) -> None:
    client = openai(
        lambda r: httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"content": "Partial answer"},
                    }
                ]
            },
        )
    )

    with caplog.at_level(logging.WARNING, logger="app.ml.llm"):
        assert client.chat(MESSAGES) == "Partial answer"

    assert "configured output token limit" in caplog.text
    assert "max_tokens=64" in caplog.text
    assert "Partial answer" not in caplog.text


def test_openai_compatible_sends_bearer_api_key() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["authorization"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"choices": [{"message": {"content": "Answer"}}]})

    assert openai(handler, api_key="test-groq-secret").chat(MESSAGES) == "Answer"
    assert seen["authorization"] == "Bearer test-groq-secret"


def test_openai_compatible_errors_do_not_expose_api_key(caplog: pytest.LogCaptureFixture) -> None:
    secret = "test-groq-secret"
    client = openai(
        lambda r: httpx.Response(401, json={"error": {"message": f"Invalid API key: {secret}"}}),
        api_key=secret,
    )

    with pytest.raises(LLMResponseError) as exc:
        client.chat(MESSAGES)

    assert secret not in str(exc.value)
    assert secret not in caplog.text


def test_openai_compatible_not_running() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMUnavailableError) as exc:
        openai(handler).chat(MESSAGES)
    assert "llama-server" in exc.value.detail


def test_openai_compatible_model_still_loading() -> None:
    with pytest.raises(LLMUnavailableError) as exc:
        openai(lambda r: httpx.Response(503, json={"error": {"message": "Loading model"}})).chat(MESSAGES)
    assert "loading" in exc.value.detail.lower()


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": ""}}]}),
        httpx.Response(400, json={"error": "context size exceeded"}),
    ],
    ids=["not-json", "no-choices", "empty-answer", "http-400"],
)
def test_openai_compatible_bad_responses(response: httpx.Response) -> None:
    with pytest.raises(LLMResponseError):
        openai(lambda r: response).chat(MESSAGES)


def test_openai_compatible_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMTimeoutError):
        openai(handler).chat(MESSAGES)
