import sys
from pathlib import Path
from types import SimpleNamespace

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

import httpx
import pytest
from app.services import llm_client
from app.services.llm_client import LLMClientError, generate_structured_json


def _set_settings(
    monkeypatch,
    llm_provider="groq",
    groq_key="",
    groq_model="openai/gpt-oss-20b",
    or_key="",
    or_model="openrouter/free",
):
    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: SimpleNamespace(
            llm_provider=llm_provider,
            groq_api_key=groq_key,
            groq_model=groq_model,
            openrouter_api_key=or_key,
            openrouter_model=or_model,
        ),
    )


def test_uses_groq_primary_when_available(monkeypatch):
    _set_settings(monkeypatch, groq_key="gsk_test_123", or_key="sk-or-test-123")
    seen_hosts = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"status": "ok", "source": "groq"}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert generate_structured_json("sys", "usr", http_client=client) == {
        "status": "ok",
        "source": "groq",
    }
    assert seen_hosts == ["api.groq.com"]


def test_falls_back_to_openrouter_on_groq_429(monkeypatch):
    _set_settings(monkeypatch, groq_key="gsk_test_123", or_key="sk-or-test-123")
    seen_hosts = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        if request.url.host == "api.groq.com":
            return httpx.Response(429, text="Rate limit exceeded")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"source": "openrouter"}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert generate_structured_json("sys", "usr", http_client=client) == {
        "source": "openrouter"
    }
    assert seen_hosts == ["api.groq.com", "openrouter.ai"]


def test_openrouter_primary_order_and_json_mode_retry(monkeypatch):
    _set_settings(monkeypatch, llm_provider="openrouter", groq_key="gsk_test_123", or_key="sk-or-test-123")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.host, request.content.decode("utf-8")))
        if len(calls) == 1:
            return httpx.Response(400, text="Provider does not support response_format json_object")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '```json\n{"recovered": true}\n```'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert generate_structured_json("sys", "usr", http_client=client) == {"recovered": True}
    assert len(calls) == 2
    assert calls[0][0] == "openrouter.ai" and '"response_format"' in calls[0][1]
    assert calls[1][0] == "openrouter.ai" and '"response_format"' not in calls[1][1]


def test_rejects_unsupported_provider_and_missing_keys(monkeypatch):
    _set_settings(monkeypatch, llm_provider="gemini", groq_key="gsk_test_123")
    with pytest.raises(LLMClientError, match="Unsupported LLM_PROVIDER"):
        generate_structured_json("sys", "usr")

    _set_settings(monkeypatch, groq_key="your-groq-api-key", or_key="")
    with pytest.raises(LLMClientError, match="GROQ_API_KEY"):
        generate_structured_json("sys", "usr")


def test_all_providers_failing_never_leaks_api_keys(monkeypatch):
    _set_settings(monkeypatch, groq_key="gsk_super_secret", or_key="sk-or-super-secret")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service unavailable")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(LLMClientError) as exc_info:
        generate_structured_json("sys", "usr", http_client=client)

    msg = str(exc_info.value)
    assert "groq" in msg and "openrouter" in msg
    assert "gsk_super_secret" not in msg
    assert "sk-or-super-secret" not in msg