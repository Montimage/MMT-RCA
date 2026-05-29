"""
MMT-RCA Analysis Service — FastAPI application entry point.

Responsibilities:
- Configure logging
- Set up the async lifespan (DB init, ModelStore init)
- Register CORS middleware
- Mount all routers
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import configure_logging, get_settings
from app.db.database import close_db, get_db, init_db
from app.routers import analysis, health, learning, projects
from app.services.model_store import ModelStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan context manager.

    Startup:
      1. Configure logging.
      2. Verify database connectivity.
      3. Initialise ModelStore (SimilarityEngine, OllamaClient, Synthesizer).

    Shutdown:
      1. Dispose database engine.
    """
    settings = get_settings()
    configure_logging(settings)
    logger.info("MMT-RCA Analysis Service starting up…")

    # Database
    try:
        await init_db()
        logger.info("Database initialised successfully.")
    except Exception as exc:
        logger.error("Database initialisation failed: %s", exc)
        # Allow startup to continue in degraded mode so health endpoint works

    # ModelStore (pass a DB session so it can auto-retrain from stored observations)
    try:
        async for db_session in get_db():
            await ModelStore.initialize(db_session=db_session)
            break
        logger.info("ModelStore initialised successfully.")
    except Exception as exc:
        logger.error("ModelStore initialisation failed: %s", exc)

    yield  # Application is running

    # Teardown
    logger.info("MMT-RCA Analysis Service shutting down…")
    await close_db()
    logger.info("Shutdown complete.")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="MMT-RCA Analysis Service",
        description=(
            "Core analysis service for the MMT-RCA platform. "
            "Receives monitoring observations, runs anomaly detection, "
            "similarity search, and LLM-driven root cause analysis."
        ),
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # --- CORS ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Tighten in production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- Routers ---
    app.include_router(health.router)
    app.include_router(projects.router)
    app.include_router(learning.router)
    app.include_router(analysis.router)

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {
            "service": "MMT-RCA Analysis Service",
            "version": "1.0.0",
            "docs": "/docs",
            "health": "/health",
        }

    return app


# Module-level app instance used by uvicorn
app = create_app()
