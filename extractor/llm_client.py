from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Tuple

import httpx

from backend.config import get_settings

logger = logging.getLogger(__name__)

_MODEL_PRICING: Dict[str, Tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4": (30.00, 60.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
    "claude-3-haiku-20240307": (0.25, 1.25),
    "deepseek/deepseek-v4-flash": (0.14, 0.28),
}


class ExtractionResult(dict):
    def __init__(
        self,
        data: Dict[str, Any],
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost_estimate_usd: float = 0.0,
        error: Optional[str] = None,
    ):
        super().__init__(data)
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.cost_estimate_usd = cost_estimate_usd
        self.error = error


class LLMProvider(ABC):
    @abstractmethod
    def complete(self, system_prompt: str, user_content: str) -> ExtractionResult:
        ...


class FakeProvider(LLMProvider):
    def __init__(self, response: Optional[Dict[str, Any]] = None):
        self._response = response or {"type": "not_recipe", "reason": "fake_provider"}
        self.call_count = 0

    def complete(self, system_prompt: str, user_content: str) -> ExtractionResult:
        self.call_count += 1
        return ExtractionResult(
            data=dict(self._response),
            prompt_tokens=10,
            completion_tokens=5,
            cost_estimate_usd=0.0,
        )


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str = "https://api.openai.com/v1/chat/completions",
        timeout: int = 60,
        max_retries: int = 3,
        connect_timeout: int = 30,
    ):
        self.model = model
        self.api_key = api_key
        self.base_url = base_url or "https://api.openai.com/v1/chat/completions"
        self.max_retries = max_retries
        read_timeout = max(timeout - connect_timeout, 30)
        self._client = httpx.Client(
            timeout=httpx.Timeout(
                connect=connect_timeout,
                read=read_timeout,
                write=read_timeout,
                pool=connect_timeout,
            ),
        )

    def complete(self, system_prompt: str, user_content: str) -> ExtractionResult:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        body = {
            "model": self.model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            response_body = self._call_with_retry(body, headers)
            result = response_body.json()
            content = result["choices"][0]["message"]["content"]
            data = json.loads(content)

            usage = result.get("usage", {}) or {}
            prompt_tokens = usage.get("prompt_tokens", 0) or 0
            completion_tokens = usage.get("completion_tokens", 0) or 0
            cost = self._estimate_cost(prompt_tokens, completion_tokens)

            return ExtractionResult(
                data=data,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_estimate_usd=cost,
            )
        except Exception as e:
            logger.exception("LLM call failed")
            return ExtractionResult(
                data={"type": "error", "message": str(e)},
                error=str(e),
            )

    def _call_with_retry(
        self, body: Dict[str, Any], headers: Dict[str, str]
    ) -> httpx.Response:
        last_error: Optional[Exception] = None

        for attempt in range(self.max_retries):
            try:
                response = self._client.post(
                    self.base_url, json=body, headers=headers
                )
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as e:
                code = e.response.status_code
                if code in (429,) or (500 <= code < 600):
                    last_error = e
                    if attempt < self.max_retries - 1:
                        delay = 2 ** attempt
                        logger.warning(
                            "HTTP %d on attempt %d/%d, retrying in %ds",
                            code, attempt + 1, self.max_retries, delay,
                        )
                        time.sleep(delay)
                    continue
                raise
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    delay = 2 ** attempt
                    logger.warning(
                        "Network error on attempt %d/%d, retrying in %ds: %s",
                        attempt + 1, self.max_retries, delay, e,
                    )
                    time.sleep(delay)
                continue

        raise last_error or RuntimeError("max retries exceeded")

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        pricing = _MODEL_PRICING.get(self.model)
        if pricing is None:
            return 0.0
        input_price, output_price = pricing
        return (prompt_tokens * input_price + completion_tokens * output_price) / 1_000_000


class LLMClient:
    def __init__(self, provider: Optional[LLMProvider] = None):
        if provider is not None:
            self._provider = provider
        else:
            settings = get_settings()
            if settings.llm_provider == "fake":
                self._provider = FakeProvider()
            else:
                timeout = settings.llm_request_timeout_seconds
                connect_timeout = min(timeout // 4, 30)
                self._provider = OpenAICompatibleProvider(
                    model=settings.llm_model,
                    api_key=settings.llm_effective_api_key,
                    base_url=settings.llm_base_url,
                    timeout=timeout,
                    connect_timeout=connect_timeout,
                )

    def extract(self, prompt: str, segment_text: str) -> ExtractionResult:
        return self._provider.complete(prompt, segment_text)


__all__ = [
    "ExtractionResult",
    "FakeProvider",
    "LLMClient",
    "LLMProvider",
    "OpenAICompatibleProvider",
]
