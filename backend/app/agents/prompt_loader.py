"""Loads versioned prompt templates from `prompts/` with SHA-256 hashing."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings


@dataclass(frozen=True)
class LoadedPrompt:
    version: str
    system_text: str
    extraction_template: str
    repair_template: str
    prompt_hash: str


def _render_template(template: str, variables: dict[str, Any]) -> str:
    rendered = template
    for key, value in variables.items():
        token = "{{" + key + "}}"
        rendered = rendered.replace(token, "" if value is None else str(value))
    return rendered


def load_prompt_pack(version: str = "v2", prompts_dir: Path | None = None) -> LoadedPrompt:
    base = prompts_dir or get_settings().prompts_dir
    vdir = base / version
    system_path = vdir / "system.txt"
    extraction_path = vdir / "extraction.txt"
    repair_path = base / "repair.txt"

    if not system_path.exists() or not extraction_path.exists():
        raise FileNotFoundError(f"Prompt version {version!r} not found under {base}")

    system_text = system_path.read_text(encoding="utf-8").strip()
    extraction_template = extraction_path.read_text(encoding="utf-8").strip()
    repair_template = repair_path.read_text(encoding="utf-8").strip() if repair_path.exists() else ""

    digest = hashlib.sha256(
        (system_text + "\n---\n" + extraction_template + "\n---\n" + repair_template).encode("utf-8")
    ).hexdigest()

    return LoadedPrompt(
        version=version,
        system_text=system_text,
        extraction_template=extraction_template,
        repair_template=repair_template,
        prompt_hash=digest,
    )


def render_extraction_prompt(prompt: LoadedPrompt, variables: dict[str, Any]) -> str:
    return _render_template(prompt.extraction_template, variables)


def render_repair_prompt(
    prompt: LoadedPrompt, *, validation_errors: str, previous_output: str
) -> str:
    truncated = previous_output[:2000] if previous_output else ""
    return _render_template(
        prompt.repair_template,
        {
            "validation_errors": validation_errors[:1200],
            "previous_output": truncated,
        },
    )


def load_message_templates(prompts_dir: Path | None = None) -> dict[str, dict[str, str]]:
    base = prompts_dir or get_settings().prompts_dir
    path = base / "templates" / "messages.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["templates"]
