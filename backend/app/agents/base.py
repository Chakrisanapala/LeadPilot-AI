"""Common LLM provider interface for LeadPilot AI qualification."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RawLLMResponse:
    text: str
    provider: str
    model_name: str
    is_live_llm: bool
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: float = 0.0
    cache_hit: bool = False


class LLMProviderError(RuntimeError):
    """Base provider failure with explicit category for error queue routing."""

    def __init__(self, message: str, *, category: str = "llm_error", retryable: bool = True) -> None:
        super().__init__(message)
        self.category = category
        self.retryable = retryable


class LLMTimeoutError(LLMProviderError):
    def __init__(self, message: str = "LLM request timed out") -> None:
        super().__init__(message, category="llm_timeout", retryable=True)


class LLMRateLimitError(LLMProviderError):
    def __init__(self, message: str = "LLM provider rate limit / quota exceeded") -> None:
        super().__init__(message, category="rate_limit", retryable=True)


class BaseLLMProvider(ABC):
    provider_name: str
    model_name: str
    is_live_llm: bool

    @abstractmethod
    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        prompt_version: str,
        prompt_hash: str,
        temperature: float = 0.0,
    ) -> RawLLMResponse:
        """Generates JSON text matching QualificationExtraction schema."""
