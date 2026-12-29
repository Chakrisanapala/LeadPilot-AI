"""Official Google GenAI SDK adapter with free-tier pacing, caching, and retries.

Uses `from google import genai` with structured Pydantic JSON schema output.
Never logs or prints API keys.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from app.agents.base import (
    BaseLLMProvider,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    RawLLMResponse,
)
from app.agents.cache import LLMResponseCache
from app.core.logging import get_logger
from app.schemas.qualification import QualificationExtraction

logger = get_logger(__name__)


class GeminiLLMProvider(BaseLLMProvider):
    provider_name = "gemini"
    is_live_llm = True

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        min_interval_seconds: float = 4.5,
        cache: LLMResponseCache | None = None,
        client_override: Any | None = None,
    ) -> None:
        if not api_key and client_override is None:
            raise LLMProviderError(
                "GEMINI_API_KEY is not configured.", category="config_error", retryable=False
            )
        if not model_name:
            raise LLMProviderError(
                "GEMINI_MODEL is not configured. Run scripts/test_gemini_connection.py first.",
                category="config_error",
                retryable=False,
            )

        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.min_interval_seconds = max(0.0, min_interval_seconds)
        self.cache = cache
        self._last_call_ts = 0.0
        self._pace_lock = threading.Lock()

        if client_override is not None:
            self._client = client_override
        else:
            from google import genai
            from google.genai import types as genai_types

            http_options = genai_types.HttpOptions(timeout=int(timeout_seconds * 1000))
            self._client = genai.Client(api_key=api_key, http_options=http_options)

    def _pace(self) -> None:
        """Simple thread-safe pacing to respect Google AI Studio free-tier RPM limits."""
        if self.min_interval_seconds <= 0:
            return
        with self._pace_lock:
            now = time.monotonic()
            wait = self.min_interval_seconds - (now - self._last_call_ts)
            if wait > 0:
                time.sleep(wait)
            self._last_call_ts = time.monotonic()

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        prompt_version: str,
        prompt_hash: str,
        temperature: float = 0.0,
    ) -> RawLLMResponse:
        cache_key = None
        if self.cache is not None:
            cache_key = self.cache.build_key(
                provider=self.provider_name,
                model_name=self.model_name,
                prompt_hash=prompt_hash,
                user_prompt=user_prompt,
                temperature=temperature,
            )
            cached = self.cache.get(cache_key)
            if cached is not None:
                return RawLLMResponse(
                    text=cached["raw_text"],
                    provider=self.provider_name,
                    model_name=self.model_name,
                    is_live_llm=True,
                    input_tokens=cached["input_tokens"],
                    output_tokens=cached["output_tokens"],
                    latency_ms=0.0,
                    cache_hit=True,
                )

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._pace()
            t0 = time.perf_counter()
            try:
                config = {
                    "system_instruction": system_prompt,
                    "temperature": temperature,
                    "response_mime_type": "application/json",
                    "response_schema": QualificationExtraction,
                }
                response = self._client.models.generate_content(
                    model=self.model_name,
                    contents=user_prompt,
                    config=config,
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                text = getattr(response, "text", None) or ""
                if not text and getattr(response, "parsed", None) is not None:
                    text = response.parsed.model_dump_json()

                usage = getattr(response, "usage_metadata", None)
                input_tokens = getattr(usage, "prompt_token_count", None)
                output_tokens = getattr(usage, "candidates_token_count", None)

                if self.cache is not None and cache_key is not None and text:
                    self.cache.set(
                        cache_key=cache_key,
                        provider=self.provider_name,
                        model_name=self.model_name,
                        prompt_version=prompt_version,
                        response_text=text,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                    )

                return RawLLMResponse(
                    text=text,
                    provider=self.provider_name,
                    model_name=self.model_name,
                    is_live_llm=True,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    latency_ms=round(elapsed_ms, 2),
                    cache_hit=False,
                )

            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                is_timeout = "timeout" in msg or "timed out" in msg or "deadline" in msg
                is_rate_limit = (
                    "429" in msg
                    or "resource_exhausted" in msg
                    or "quota" in msg
                    or "rate limit" in msg
                )
                if attempt < self.max_retries and (is_timeout or is_rate_limit or "503" in msg or "500" in msg):
                    backoff = min(30.0, (2.0 ** attempt) * (4.0 if is_rate_limit else 1.5))
                    # Small deterministic-ish jitter bounded safely
                    jitter = (time.monotonic_ns() % 500) / 1000.0
                    logger.warning(
                        "Gemini transient error; backing off",
                        extra={
                            "extra_data": {
                                "attempt": attempt + 1,
                                "backoff_s": round(backoff + jitter, 2),
                                "rate_limit": is_rate_limit,
                                "timeout": is_timeout,
                            }
                        },
                    )
                    time.sleep(backoff + jitter)
                    continue

                if is_timeout:
                    raise LLMTimeoutError(f"Gemini request timed out after {attempt + 1} attempt(s).") from exc
                if is_rate_limit:
                    raise LLMRateLimitError(
                        "Gemini free-tier quota or rate limit exceeded (HTTP 429). "
                        "Evaluation progress is resumable; wait briefly and rerun."
                    ) from exc
                raise LLMProviderError(
                    f"Gemini API error ({type(exc).__name__}): {str(exc)[:240]}",
                    category="llm_error",
                    retryable=False,
                ) from exc

        raise LLMProviderError(f"Gemini failed after retries: {type(last_exc).__name__}")
