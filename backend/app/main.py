"""FastAPI application entrypoint for LeadPilot AI."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import crm, ingest, system
from app.core.config import get_settings
from app.core.logging import configure_logging, correlation_id_var, get_logger
from app.database.session import init_db

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    cfg = get_settings()
    configure_logging(cfg.log_level)
    init_db()
    if cfg.provider_fallback_reason:
        logger.warning(
            "LLM provider notice",
            extra={"extra_data": {"effective_provider": cfg.effective_llm_provider, "reason": cfg.provider_fallback_reason}},
        )
    else:
        logger.info(
            "LeadPilot AI initialized with live LLM provider",
            extra={"extra_data": {"provider": cfg.effective_llm_provider, "model": cfg.gemini_model}},
        )
    yield


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title="LeadPilot AI API",
        description="Intelligent Lead Qualification, Scoring, Routing and Sales Automation (Prewise Digital Assessment).",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_trace_id(request: Request, call_next: object) -> JSONResponse:
        trace_id = request.headers.get("X-Trace-Id") or uuid.uuid4().hex
        correlation_id_var.set(trace_id)
        try:
            response = await call_next(request)  # type: ignore[misc]
            response.headers["X-Trace-Id"] = trace_id
            return response
        except Exception as exc:
            logger.exception("Unhandled API exception", extra={"extra_data": {"path": request.url.path}})
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "Internal server error. Details have been safely logged.",
                    "trace_id": trace_id,
                    "error_type": type(exc).__name__,
                },
            )

    prefix = cfg.api_prefix
    app.include_router(system.router, prefix=prefix, tags=["System"])
    app.include_router(ingest.router, prefix=prefix, tags=["Ingestion"])
    app.include_router(crm.router, prefix=prefix, tags=["CRM & Evaluation"])

    @app.get("/")
    def root() -> dict[str, str]:
        return {
            "service": cfg.app_name,
            "docs": "/docs",
            "health": f"{prefix}/health",
        }

    return app


app = create_app()
