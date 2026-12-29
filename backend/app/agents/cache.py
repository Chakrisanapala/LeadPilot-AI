"""SQLite disk cache for LLM extraction calls to protect free-tier API quotas."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class LLMResponseCache:
    """Thread-safe key-value SQLite cache keyed by (provider, model, prompt_hash, input_hash)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_table()

    def _init_table(self) -> None:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS llm_cache (
                    cache_key TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def build_key(
        *,
        provider: str,
        model_name: str,
        prompt_hash: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        raw = f"{provider}|{model_name}|{prompt_hash}|{temperature:.2f}|{user_prompt}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, cache_key: str) -> dict[str, Any] | None:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT response_json, input_tokens, output_tokens FROM llm_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if not row:
            return None
        return {
            "raw_text": row[0],
            "input_tokens": row[1],
            "output_tokens": row[2],
        }

    def set(
        self,
        *,
        cache_key: str,
        provider: str,
        model_name: str,
        prompt_version: str,
        response_text: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO llm_cache
                (cache_key, provider, model_name, prompt_version, response_json, input_tokens, output_tokens, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_key,
                    provider,
                    model_name,
                    prompt_version,
                    json.dumps(response_text) if not isinstance(response_text, str) else response_text,
                    input_tokens,
                    output_tokens,
                    datetime.now(UTC).isoformat(),
                ),
            )
            conn.commit()
