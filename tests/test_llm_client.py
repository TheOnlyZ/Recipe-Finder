from __future__ import annotations

from typing import Any, Dict, Optional

import pytest


class TestExtractionResult:
    def test_is_dict(self):
        from extractor.llm_client import ExtractionResult

        result = ExtractionResult({"type": "not_recipe", "reason": "test"})
        assert result["type"] == "not_recipe"
        assert result["reason"] == "test"

    def test_token_and_cost_attrs(self):
        from extractor.llm_client import ExtractionResult

        result = ExtractionResult(
            {"type": "recipe"},
            prompt_tokens=50,
            completion_tokens=30,
            cost_estimate_usd=0.00012,
        )
        assert result.prompt_tokens == 50
        assert result.completion_tokens == 30
        assert result.cost_estimate_usd == 0.00012
        assert result.error is None

    def test_error_attr(self):
        from extractor.llm_client import ExtractionResult

        result = ExtractionResult(
            {"type": "error", "message": "something broke"},
            error="something broke",
        )
        assert result.error == "something broke"


class TestFakeProvider:
    def test_default_response(self):
        from extractor.llm_client import FakeProvider

        provider = FakeProvider()
        result = provider.complete("prompt", "text")
        assert result["type"] == "not_recipe"
        assert result["reason"] == "fake_provider"

    def test_custom_response(self):
        from extractor.llm_client import FakeProvider

        custom = {"type": "recipe", "title": "Test Recipe"}
        provider = FakeProvider(response=custom)
        result = provider.complete("prompt", "text")
        assert result["type"] == "recipe"
        assert result["title"] == "Test Recipe"

    def test_call_count(self):
        from extractor.llm_client import FakeProvider

        provider = FakeProvider()
        assert provider.call_count == 0
        provider.complete("p", "t")
        assert provider.call_count == 1
        provider.complete("p", "t")
        provider.complete("p", "t")
        assert provider.call_count == 3

    def test_fake_response_not_mutated(self):
        from extractor.llm_client import FakeProvider

        custom = {"type": "recipe", "title": "Test"}
        provider = FakeProvider(response=custom)
        result = provider.complete("prompt", "text")
        assert result["title"] == "Test"
        custom["title"] = "Mutated"
        assert result["title"] == "Test"

    def test_token_and_cost_defaults(self):
        from extractor.llm_client import FakeProvider

        provider = FakeProvider()
        result = provider.complete("p", "t")
        assert result.prompt_tokens == 10
        assert result.completion_tokens == 5
        assert result.cost_estimate_usd == 0.0


class TestLLMClientProviderSelection:
    def test_uses_fake_when_provider_is_fake(self, monkeypatch):
        from extractor.llm_client import LLMClient, FakeProvider

        monkeypatch.setenv("LLM_PROVIDER", "fake")
        from backend.config import get_settings
        get_settings.cache_clear()

        client = LLMClient()
        result = client.extract("prompt", "text")
        assert result["type"] == "not_recipe"
        assert isinstance(client._provider, FakeProvider)

        get_settings.cache_clear()

    def test_injected_provider_overrides_settings(self):
        from extractor.llm_client import LLMClient, FakeProvider

        custom = {"type": "recipe", "title": "Injected"}
        provider = FakeProvider(response=custom)
        client = LLMClient(provider=provider)
        result = client.extract("prompt", "text")
        assert result["title"] == "Injected"

    def test_uses_openai_when_provider_is_openai(self, monkeypatch):
        from extractor.llm_client import LLMClient, OpenAICompatibleProvider

        monkeypatch.setenv("LLM_PROVIDER", "openai")
        monkeypatch.setenv("LLM_MODEL", "fake-recipe-extractor")
        monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
        monkeypatch.setenv("LLM_BASE_URL", "https://fake-endpoint.test/v1/chat/completions")
        from backend.config import get_settings
        get_settings.cache_clear()

        client = LLMClient()
        assert isinstance(client._provider, OpenAICompatibleProvider)
        assert client._provider.model == "fake-recipe-extractor"
        assert client._provider.api_key == "sk-test-key"

        get_settings.cache_clear()


class TestOpenAIProviderRetries:
    def test_non_retryable_http_error_returns_error(self):
        from extractor.llm_client import OpenAICompatibleProvider

        import httpx

        provider = OpenAICompatibleProvider(
            model="test-model",
            api_key="sk-test",
            timeout=2,
            max_retries=2,
        )

        request = httpx.Request("POST", "http://fake.test")

        def _fail(body, headers):
            raise httpx.HTTPStatusError(
                "Bad Request",
                request=request,
                response=httpx.Response(400, request=request),
            )

        provider._call_with_retry = _fail

        result = provider.complete("prompt", "text")
        assert result["type"] == "error"
        assert result.error is not None

    def test_retryable_http_error_returns_error_after_retries(self, monkeypatch):
        from extractor.llm_client import OpenAICompatibleProvider

        import httpx

        call_count = 0
        real_post = httpx.Client.post

        def _failing_post(self_obj, url, **kwargs):
            nonlocal call_count
            call_count += 1
            request = httpx.Request("POST", url)
            raise httpx.HTTPStatusError(
                "Too Many Requests",
                request=request,
                response=httpx.Response(429, request=request),
            )

        monkeypatch.setattr(httpx.Client, "post", _failing_post)

        provider = OpenAICompatibleProvider(
            model="test-model",
            api_key="sk-test",
            timeout=2,
            max_retries=3,
        )

        result = provider.complete("prompt", "text")
        assert result["type"] == "error"
        assert call_count == 3

    def test_cost_estimation(self):
        from extractor.llm_client import OpenAICompatibleProvider

        provider = OpenAICompatibleProvider(
            model="gpt-4o-mini",
            api_key="sk-test",
        )

        cost = provider._estimate_cost(1000, 500)
        expected = (1000 * 0.15 + 500 * 0.60) / 1_000_000
        assert cost == pytest.approx(expected)

    def test_cost_estimation_unknown_model(self):
        from extractor.llm_client import OpenAICompatibleProvider

        provider = OpenAICompatibleProvider(
            model="some-unknown-model",
            api_key="sk-test",
        )

        cost = provider._estimate_cost(1000, 500)
        assert cost == 0.0
