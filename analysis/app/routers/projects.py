"""
Projects router.

GET  /projects              — list all projects
POST /projects              — create a project
GET  /projects/{project_id} — get project details with KB + session counts
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.schemas import ProjectCreate, ProjectResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectResponse])
async def list_projects(db: AsyncSession = Depends(get_db)) -> list[ProjectResponse]:
    """Return all projects ordered by creation time."""
    try:
        result = await db.execute(
            text(
                """
                SELECT
                    p.id,
                    p.name,
                    p.description,
                    p.config,
                    p.created_at,
                    COUNT(DISTINCT k.id)  AS kb_entry_count,
                    COUNT(DISTINCT ls.id) AS session_count
                FROM projects p
                LEFT JOIN kb_entries k     ON k.project_id = p.id
                LEFT JOIN learning_sessions ls ON ls.project_id = p.id
                GROUP BY p.id
                ORDER BY p.created_at DESC
                """
            )
        )
        rows = result.mappings().all()
        return [
            ProjectResponse(
                id=str(r["id"]),
                name=r["name"],
                description=r.get("description"),
                config=r.get("config") or {},
                created_at=r["created_at"],
                kb_entry_count=int(r["kb_entry_count"]),
                session_count=int(r["session_count"]),
            )
            for r in rows
        ]
    except Exception as exc:
        logger.error("list_projects error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve projects",
        ) from exc


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate, db: AsyncSession = Depends(get_db)
) -> ProjectResponse:
    """Create a new project."""
    import json

    project_id = str(uuid.uuid4())
    try:
        result = await db.execute(
            text(
                """
                INSERT INTO projects (id, name, description, config)
                VALUES (:id, :name, :description, CAST(:config AS jsonb))
                RETURNING id, name, description, config, created_at
                """
            ),
            {
                "id": project_id,
                "name": body.name,
                "description": body.description,
                "config": json.dumps(body.config),
            },
        )
        row = result.mappings().first()
        if row is None:
            raise RuntimeError("INSERT returned no row")
        return ProjectResponse(
            id=str(row["id"]),
            name=row["name"],
            description=row.get("description"),
            config=row.get("config") or {},
            created_at=row["created_at"],
        )
    except Exception as exc:
        logger.error("create_project error: %s", exc)
        if "unique" in str(exc).lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Project '{body.name}' already exists",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create project",
        ) from exc


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str, db: AsyncSession = Depends(get_db)
) -> ProjectResponse:
    """Get a project by its ID or name, including KB and session counts."""
    try:
        result = await db.execute(
            text(
                """
                SELECT
                    p.id,
                    p.name,
                    p.description,
                    p.config,
                    p.created_at,
                    COUNT(DISTINCT k.id)  AS kb_entry_count,
                    COUNT(DISTINCT ls.id) AS session_count
                FROM projects p
                LEFT JOIN kb_entries k         ON k.project_id  = p.id
                LEFT JOIN learning_sessions ls ON ls.project_id = p.id
                WHERE p.id::text = :pid OR p.name = :name
                GROUP BY p.id
                """
            ),
            {"pid": project_id, "name": project_id},
        )
        row = result.mappings().first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Project '{project_id}' not found",
            )
        return ProjectResponse(
            id=str(row["id"]),
            name=row["name"],
            description=row.get("description"),
            config=row.get("config") or {},
            created_at=row["created_at"],
            kb_entry_count=int(row["kb_entry_count"]),
            session_count=int(row["session_count"]),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_project error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve project",
        ) from exc
