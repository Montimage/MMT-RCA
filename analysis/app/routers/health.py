"""
Health check router.

GET /health — returns service status, DB connectivity, and Ollama availability.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.schemas import HealthResponse
from app.services.model_store import ModelStore

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """
    Return service health including DB and Ollama status.

    Status is "ok" only if both the database and Ollama are reachable.
    Status is "degraded" if either component is unavailable.
    """
    # --- DB check ---
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.warning("Health check: DB not reachable: %s", exc)

    # --- Ollama check ---
    ollama_ok = False
    ollama_model = ""
    try:
        client = ModelStore.get_ollama_client()
        ollama_model = client.model
        ollama_ok = await client.is_available()
    except Exception as exc:
        logger.warning("Health check: Ollama not reachable: %s", exc)

    overall = "ok" if (db_ok and ollama_ok) else "degraded"

    return HealthResponse(
        status=overall,
        db=db_ok,
        ollama=ollama_ok,
        ollama_model=ollama_model,
    )
