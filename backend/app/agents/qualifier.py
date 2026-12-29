"""Schema-validated LLM qualification runner with bounded repair retries & fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.agents.base import BaseLLMProvider, LLMProviderError
from app.agents.cache import LLMResponseCache
from app.agents.gemini_provider import GeminiLLMProvider
from app.agents.mock_provider import MockLLMProvider
from app.agents.prompt_loader import load_prompt_pack, render_extraction_prompt, render_repair_prompt
from app.core.config import Settings, get_settings
from app.schemas.qualification import QualificationExtraction


@dataclass
class QualificationOutcome:
    extraction: QualificationExtraction
    provider: str
    model_name: str
    prompt_version: str
    prompt_hash: str
    is_live_llm: bool
    validation_status: str  # VALID | REPAIRED | FALLBACK
    repair_attempts: int = 0
    latency_ms: float = 0.0
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    cache_hit: bool = False
    errors: list[str] = field(default_factory=list)


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return text


def estimate_cost_usd(
    settings: Settings,
    *,
    model_name: str,
    input_tokens: int | None,
    output_tokens: int | None,
    is_live_llm: bool,
) -> float | None:
    if not is_live_llm or input_tokens is None or output_tokens is None:
        return None
    in_rate, out_rate = settings.get_model_cost_rates(model_name)
    if in_rate is None or out_rate is None:
        return None
    cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
    return round(cost, 8)


def build_llm_provider(settings: Settings | None = None) -> BaseLLMProvider:
    cfg = settings or get_settings()
    if cfg.effective_llm_provider == "gemini":
        cache = LLMResponseCache(cfg.resolved_cache_path) if cfg.llm_cache_enabled else None
        return GeminiLLMProvider(
            api_key=cfg.gemini_api_key.get_secret_value().strip(),
            model_name=cfg.gemini_model.strip(),
            timeout_seconds=cfg.llm_timeout_seconds,
            max_retries=cfg.llm_max_retries,
            min_interval_seconds=cfg.llm_min_interval_seconds,
            cache=cache,
        )
    return MockLLMProvider()


class LeadQualifier:
    """Runs prompt rendering -> LLM -> Pydantic validation -> bounded repair -> safe fallback."""

    def __init__(
        self,
        *,
        provider: BaseLLMProvider | None = None,
        settings: Settings | None = None,
        max_repair_attempts: int | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or build_llm_provider(self.settings)
        self.max_repair_attempts = (
            max_repair_attempts
            if max_repair_attempts is not None
            else self.settings.llm_max_repair_attempts
        )

    def qualify(
        self,
        *,
        prompt_variables: dict[str, Any],
        prompt_version: str | None = None,
    ) -> QualificationOutcome:
        version = prompt_version or self.settings.active_prompt_version
        loaded = load_prompt_pack(version, self.settings.prompts_dir)
        user_prompt = render_extraction_prompt(loaded, prompt_variables)

        total_latency = 0.0
        total_in_tokens = 0
        total_out_tokens = 0
        has_token_counts = False
        cache_hit = False
        errors: list[str] = []
        last_raw_text = ""

        # Attempt 0: initial call
        try:
            raw_resp = self.provider.generate_json(
                system_prompt=loaded.system_text,
                user_prompt=user_prompt,
                prompt_version=loaded.version,
                prompt_hash=loaded.prompt_hash,
                temperature=self.settings.llm_temperature,
            )
            total_latency += raw_resp.latency_ms
            cache_hit = raw_resp.cache_hit
            if raw_resp.input_tokens is not None and raw_resp.output_tokens is not None:
                has_token_counts = True
                total_in_tokens += raw_resp.input_tokens
                total_out_tokens += raw_resp.output_tokens
            last_raw_text = raw_resp.text
        except LLMProviderError as exc:
            errors.append(f"{exc.category}: {exc}")
            # Safe conservative fallback so the lead goes to human review + error queue
            return QualificationOutcome(
                extraction=QualificationExtraction(
                    extraction_confidence=0.10,
                    missing_fields=["business_need", "budget", "timeline", "decision_maker"],
                ),
                provider=self.provider.provider_name,
                model_name=self.provider.model_name,
                prompt_version=loaded.version,
                prompt_hash=loaded.prompt_hash,
                is_live_llm=self.provider.is_live_llm,
                validation_status="FALLBACK",
                repair_attempts=0,
                latency_ms=round(total_latency, 2),
                errors=errors,
            )

        # Validation + bounded repair loop (max 2 repair attempts)
        for attempt in range(self.max_repair_attempts + 1):
            cleaned = _strip_json_fences(last_raw_text)
            try:
                parsed_json = json.loads(cleaned)
                if not isinstance(parsed_json, dict):
                    raise ValueError("Top-level JSON must be an object.")
                validated = QualificationExtraction.model_validate(parsed_json)
                status = "VALID" if attempt == 0 else "REPAIRED"
                in_tok = total_in_tokens if has_token_counts else None
                out_tok = total_out_tokens if has_token_counts else None
                return QualificationOutcome(
                    extraction=validated,
                    provider=self.provider.provider_name,
                    model_name=self.provider.model_name,
                    prompt_version=loaded.version,
                    prompt_hash=loaded.prompt_hash,
                    is_live_llm=self.provider.is_live_llm,
                    validation_status=status,
                    repair_attempts=attempt,
                    latency_ms=round(total_latency, 2),
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    estimated_cost_usd=estimate_cost_usd(
                        self.settings,
                        model_name=self.provider.model_name,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        is_live_llm=self.provider.is_live_llm,
                    ),
                    cache_hit=cache_hit,
                    errors=errors,
                )
            except (json.JSONDecodeError, ValidationError, ValueError) as val_exc:
                err_summary = str(val_exc)[:800]
                errors.append(f"attempt_{attempt}_validation_error: {err_summary}")
                if attempt >= self.max_repair_attempts:
                    break
                # Trigger bounded repair prompt
                repair_prompt = render_repair_prompt(
                    loaded,
                    validation_errors=err_summary,
                    previous_output=last_raw_text,
                )
                try:
                    repair_resp = self.provider.generate_json(
                        system_prompt=loaded.system_text,
                        user_prompt=repair_prompt,
                        prompt_version=f"{loaded.version}-repair-{attempt + 1}",
                        prompt_hash=loaded.prompt_hash,
                        temperature=0.0,
                    )
                    total_latency += repair_resp.latency_ms
                    if repair_resp.input_tokens is not None and repair_resp.output_tokens is not None:
                        has_token_counts = True
                        total_in_tokens += repair_resp.input_tokens
                        total_out_tokens += repair_resp.output_tokens
                    last_raw_text = repair_resp.text
                except LLMProviderError as rep_exc:
                    errors.append(f"repair_{attempt + 1}_provider_error: {rep_exc}")
                    break

        in_tok = total_in_tokens if has_token_counts else None
        out_tok = total_out_tokens if has_token_counts else None
        return QualificationOutcome(
            extraction=QualificationExtraction(
                extraction_confidence=0.10,
                missing_fields=["business_need", "budget", "timeline", "decision_maker"],
            ),
            provider=self.provider.provider_name,
            model_name=self.provider.model_name,
            prompt_version=loaded.version,
            prompt_hash=loaded.prompt_hash,
            is_live_llm=self.provider.is_live_llm,
            validation_status="FALLBACK",
            repair_attempts=self.max_repair_attempts,
            latency_ms=round(total_latency, 2),
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(
                self.settings,
                model_name=self.provider.model_name,
                input_tokens=in_tok,
                output_tokens=out_tok,
                is_live_llm=self.provider.is_live_llm,
            ),
            cache_hit=False,
            errors=errors,
        )
