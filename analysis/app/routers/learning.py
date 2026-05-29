"""
Learning router.

POST /learning/sessions                         — create + start a learning session
POST /learning/sessions/{session_id}/observations — add observation to the session
POST /learning/sessions/{session_id}/stop       — stop recording + trigger processing
GET  /learning/sessions/{session_id}            — get session status
GET  /learning/kb/{project_id}                  — list KB entries for a project
DELETE /learning/kb/{kb_entry_id}               — delete a KB entry
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.schemas import (
    KBEntryCreate,
    KBEntryResponse,
    ObservationIn,
    SessionCreate,
    SessionResponse,
)
from app.services.learner import Learner

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/learning", tags=["learning"])


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_session(
    body: SessionCreate, db: AsyncSession = Depends(get_db)
) -> SessionResponse:
    """Create and immediately start a new learning session."""
    # Resolve project UUID
    proj_uuid = await _resolve_project_id(body.project_id, db)

    session_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    try:
        await db.execute(
            text(
                """
                INSERT INTO learning_sessions
                    (id, project_id, label, description, event_type, tags, started_at, status)
                VALUES
                    (:id, :project_id, :label, :description, :event_type, :tags, :started_at, 'RECORDING')
                """
            ),
            {
                "id": session_id,
                "project_id": proj_uuid,
                "label": body.label,
                "description": body.description,
                "event_type": body.event_type,
                "tags": body.tags,
                "started_at": now,
            },
        )
        logger.info("Learning session %s created for project '%s'", session_id, body.project_id)
        return SessionResponse(
            id=session_id,
            status="RECORDING",
            label=body.label,
            observation_count=0,
        )
    except Exception as exc:
        logger.error("create_session error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create learning session",
        ) from exc


@router.post(
    "/sessions/{session_id}/observations",
    status_code=status.HTTP_201_CREATED,
)
async def add_observation(
    session_id: str,
    body: ObservationIn,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Add a single observation to a recording session.

    The observation is stored in raw_observations and the session counter is incremented.
    """
    # Verify session exists and is RECORDING
    session = await _load_session(session_id, db)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session["status"] != "RECORDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session is not in RECORDING state (current: {session['status']})",
        )

    obs_id = str(uuid.uuid4())
    project_id = str(session["project_id"])

    try:
        await db.execute(
            text(
                """
                INSERT INTO raw_observations (id, project_id, timestamp, source_id, attributes)
                VALUES (:id, :project_id, :timestamp, :source_id, CAST(:attributes AS jsonb))
                """
            ),
            {
                "id": obs_id,
                "project_id": project_id,
                "timestamp": body.timestamp,
                "source_id": body.source_id,
                "attributes": json.dumps(body.attributes),
            },
        )
        # Increment counter
        await db.execute(
            text(
                "UPDATE learning_sessions SET observation_count = observation_count + 1 WHERE id = :id"
            ),
            {"id": session_id},
        )
        return {"observation_id": obs_id, "status": "recorded"}
    except Exception as exc:
        logger.error("add_observation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to record observation",
        ) from exc


@router.post("/sessions/{session_id}/stop")
async def stop_session(
    session_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Mark the session as ended and trigger background learning.

    Returns immediately with {status: "processing"}.
    """
    session = await _load_session(session_id, db)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session["status"] not in ("RECORDING",):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session cannot be stopped from state '{session['status']}'",
        )

    now = datetime.now(timezone.utc)
    try:
        await db.execute(
            text(
                """
                UPDATE learning_sessions
                SET ended_at = :ended_at, status = 'PROCESSING'
                WHERE id = :id
                """
            ),
            {"ended_at": now, "id": session_id},
        )
    except Exception as exc:
        logger.error("stop_session update error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to stop session",
        ) from exc

    # Trigger background processing
    background_tasks.add_task(_run_learner_background, session_id)

    return {"session_id": session_id, "status": "processing"}


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str, db: AsyncSession = Depends(get_db)
) -> SessionResponse:
    """Get the current status of a learning session."""
    session = await _load_session(session_id, db)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return SessionResponse(
        id=str(session["id"]),
        status=str(session["status"]),
        label=str(session["label"]),
        observation_count=int(session.get("observation_count") or 0),
    )


# ---------------------------------------------------------------------------
# Knowledge base
# ---------------------------------------------------------------------------


@router.get("/kb/{project_id}", response_model=list[KBEntryResponse])
async def list_kb_entries(
    project_id: str, db: AsyncSession = Depends(get_db)
) -> list[KBEntryResponse]:
    """List all KB entries for a project."""
    try:
        result = await db.execute(
            text(
                """
                SELECT k.id, k.label, k.description, k.event_type,
                       k.tags, k.confidence, k.created_at
                FROM kb_entries k
                JOIN projects p ON k.project_id = p.id
                WHERE p.name = :name OR p.id::text = :pid
                ORDER BY k.created_at DESC
                """
            ),
            {"name": project_id, "pid": project_id},
        )
        rows = result.mappings().all()
        return [
            KBEntryResponse(
                id=str(r["id"]),
                label=r["label"],
                description=r.get("description"),
                event_type=r["event_type"],
                tags=list(r.get("tags") or []),
                confidence=int(r.get("confidence") or 0),
                created_at=r["created_at"],
            )
            for r in rows
        ]
    except Exception as exc:
        logger.error("list_kb_entries error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve KB entries",
        ) from exc


@router.delete("/kb/{kb_entry_id}", status_code=status.HTTP_200_OK)
async def delete_kb_entry(
    kb_entry_id: str, db: AsyncSession = Depends(get_db)
) -> dict:
    """Delete a KB entry by ID."""
    try:
        result = await db.execute(
            text("DELETE FROM kb_entries WHERE id = :id RETURNING id"),
            {"id": kb_entry_id},
        )
        row = result.first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"KB entry '{kb_entry_id}' not found",
            )
        logger.info("KB entry %s deleted", kb_entry_id)
        return {"deleted": kb_entry_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("delete_kb_entry error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete KB entry",
        ) from exc


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _load_session(session_id: str, db: AsyncSession) -> dict | None:
    result = await db.execute(
        text("SELECT * FROM learning_sessions WHERE id = :id"),
        {"id": session_id},
    )
    row = result.mappings().first()
    return dict(row) if row else None


async def _resolve_project_id(project_name_or_id: str, db: AsyncSession) -> str:
    """Return the project UUID for a given name or UUID string."""
    result = await db.execute(
        text("SELECT id FROM projects WHERE name = :name OR id::text = :pid"),
        {"name": project_name_or_id, "pid": project_name_or_id},
    )
    row = result.mappings().first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_name_or_id}' not found",
        )
    return str(row["id"])


async def _run_learner_background(session_id: str) -> None:
    """Background task: run the learner for a session with its own DB session."""
    import asyncio
    from app.db.database import _get_session_factory

    # Wait for in-flight observations to commit before processing.
    # The MQTT publisher fires every 5s; an extra buffer prevents a race condition
    # where the learner runs before the last batch is written to DB.
    await asyncio.sleep(8)

    logger.info("Background learner started for session %s", session_id)
    session_factory = _get_session_factory()
    async with session_factory() as db_session:
        try:
            learner = Learner()
            result = await learner.process_session(session_id, db_session)
            logger.info("Background learner finished for session %s: %s", session_id, result)
        except Exception as exc:
            logger.error("Background learner failed for session %s: %s", session_id, exc)
            await db_session.rollback()
