"""Standalone Gemini API connection & model discovery test for LeadPilot AI.

Usage (from repo root):
    backend\\.venv\\Scripts\\python.exe scripts\\test_gemini_connection.py

Security:
- Never prints or logs GEMINI_API_KEY.
- Reads GEMINI_API_KEY and GEMINI_MODEL from backend/.env.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ENV = REPO_ROOT / "backend" / ".env"


class SmokeCheckResponse(BaseModel):
    service_category: str | None = Field(default=None)
    budget_inr: float | None = Field(default=None)
    ok: bool = True


def main() -> int:
    if BACKEND_ENV.exists():
        load_dotenv(BACKEND_ENV)
    else:
        print(f"ERROR: Missing {BACKEND_ENV}. Copy backend/.env.example to backend/.env first.")
        return 1

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    configured_model = os.getenv("GEMINI_MODEL", "").strip()

    if not api_key:
        print("ERROR: GEMINI_API_KEY is empty in backend/.env.")
        print("Open backend/.env locally, paste your Google AI Studio key after GEMINI_API_KEY=, and re-run.")
        return 1

    print(f"Loaded backend/.env (key length: {len(api_key)} chars, value NOT printed).")

    try:
        import httpx
        from google import genai
        from google.genai import errors as genai_errors
    except ImportError:
        print("ERROR: google-genai SDK not installed in active interpreter.")
        print("Run: backend\\.venv\\Scripts\\python.exe scripts\\test_gemini_connection.py")
        return 1

    request_errors = (
        genai_errors.APIError,
        httpx.HTTPError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
    )

    client = genai.Client(api_key=api_key)

    print("\n1. Discovering available Flash models for your key...")
    flash_models: list[str] = []
    try:
        for model in client.models.list():
            name = getattr(model, "name", "") or ""
            short = name.removeprefix("models/")
            if "flash" in short.lower() or "helium" in short.lower():
                actions = getattr(model, "supported_actions", None) or []
                if not actions or "generateContent" in actions:
                    flash_models.append(short)
        if flash_models:
            print("Available Flash-class models:")
            for m in sorted(set(flash_models))[:20]:
                print(f"  - {m}")
        else:
            print("No Flash-named models returned; check your key permissions in Google AI Studio.")
    except request_errors as exc:
        print(f"WARNING: Could not list models ({type(exc).__name__}: {exc})")

    target_model = configured_model or (flash_models[0] if flash_models else "gemini-2.5-flash")
    print(f"\n2. Testing structured JSON output with model: {target_model}")

    t0 = time.perf_counter()
    try:
        response = client.models.generate_content(
            model=target_model,
            contents=(
                "Extract JSON from this synthetic test enquiry: "
                "'We need a website for our bakery, budget around 50k INR.'"
            ),
            config={
                "response_mime_type": "application/json",
                "response_schema": SmokeCheckResponse,
                "temperature": 0.0,
            },
        )
    except request_errors as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}")
        if not configured_model:
            print("Tip: Set GEMINI_MODEL in backend/.env to one of the models listed above.")
        return 1

    elapsed_ms = (time.perf_counter() - t0) * 1000
    usage = getattr(response, "usage_metadata", None)
    prompt_tokens = getattr(usage, "prompt_token_count", None)
    output_tokens = getattr(usage, "candidates_token_count", None)

    print(f"SUCCESS in {elapsed_ms:.0f} ms")
    print(f"Parsed response: {response.parsed}")
    print(f"Token usage: prompt={prompt_tokens}, output={output_tokens}")

    if not configured_model:
        print(f"\nACTION: Set `GEMINI_MODEL={target_model}` in backend/.env before running live evaluations.")
    else:
        print("\nGemini connection is ready for LeadPilot AI live qualification & evaluation!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
