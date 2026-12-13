import pytest
from pydantic import SecretStr

from app.config import Settings
from app.ml.llm import OllamaClient, OpenAICompatibleClient, get_llm_client

KEY = "k" * 40


def settings(**kwargs) -> Settings:  # type: ignore[no-untyped-def]
    return Settings(_env_file=None, jwt_secret_key=KEY, **kwargs)


def test_provider_defaults() -> None:
    assert settings().llm_provider == "ollama"
    ollama = settings(llm_provider="ollama")
    assert (ollama.llm_base_url, ollama.llm_model) == ("http://localhost:11434", "llama3.2:3b")
    compat = settings(llm_provider="openai_compatible")
    assert (compat.llm_base_url, compat.llm_model) == ("http://127.0.0.1:8080/v1", "local")
    assert settings(llm_provider="none").llm_base_url == ""


def test_groq_defaults_and_api_key_validation() -> None:
    with pytest.raises(ValueError, match="LLM_API_KEY is required"):
        settings(llm_provider="groq")
    with pytest.raises(ValueError, match="LLM_API_KEY is required"):
        settings(llm_provider="groq", llm_api_key="  ")

    groq = settings(llm_provider="groq", llm_api_key="test-groq-secret")
    assert (groq.llm_base_url, groq.llm_model) == (
        "https://api.groq.com/openai/v1",
        "openai/gpt-oss-120b",
    )
    assert groq.llm_api_key == SecretStr("test-groq-secret")
    assert "test-groq-secret" not in repr(groq)


def test_overrides_and_trailing_slash() -> None:
    s = settings(llm_provider="ollama", llm_base_url="http://10.0.0.5:11434/", llm_model="qwen2.5:3b")
    assert (s.llm_base_url, s.llm_model) == ("http://10.0.0.5:11434", "qwen2.5:3b")


def test_invalid_values_rejected() -> None:
    with pytest.raises(ValueError):
        settings(llm_base_url="ftp://nope")
    with pytest.raises(ValueError):
        settings(llm_num_ctx=1024, llm_max_tokens=512)  # no room left for the prompt
    with pytest.raises(ValueError):
        settings(llm_temperature=3)


def test_factory_builds_the_right_client(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings

    live = get_settings()
    get_llm_client.cache_clear()
    try:
        monkeypatch.setattr(live, "llm_provider", "none")
        assert get_llm_client() is None
        get_llm_client.cache_clear()
        monkeypatch.setattr(live, "llm_provider", "ollama")
        assert isinstance(get_llm_client(), OllamaClient)
        get_llm_client.cache_clear()
        monkeypatch.setattr(live, "llm_provider", "openai_compatible")
        assert isinstance(get_llm_client(), OpenAICompatibleClient)
        get_llm_client.cache_clear()
        monkeypatch.setattr(live, "llm_provider", "groq")
        monkeypatch.setattr(live, "llm_api_key", SecretStr("test-groq-secret"))
        monkeypatch.setattr(live, "llm_base_url", "https://api.groq.com/openai/v1")
        monkeypatch.setattr(live, "llm_model", "openai/gpt-oss-120b")
        client = get_llm_client()
        assert isinstance(client, OpenAICompatibleClient)
        assert client._http.headers["Authorization"] == "Bearer test-groq-secret"
        assert str(client._http.base_url) == "https://api.groq.com/openai/v1/"
    finally:
        get_llm_client.cache_clear()
