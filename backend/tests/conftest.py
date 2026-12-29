"""Shared pytest fixtures providing an isolated temporary SQLite database per test."""

from __future__ import annotations

import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import reset_settings_cache  # noqa: E402
from app.database.session import configure_database, get_session_factory, init_db  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_leadpilot.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("ADMIN_API_KEY", "")
    reset_settings_cache()

    configure_database(db_url)
    init_db()
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
        reset_settings_cache()


@pytest.fixture()
def client(isolated_db: Session) -> Generator[TestClient, None, None]:
    app = create_app()
    with TestClient(app) as tc:
        yield tc
