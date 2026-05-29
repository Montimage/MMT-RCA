"""
Analysis router.

POST /analyze                            — main RCA analysis endpoint
GET  /events/{project_id}               — list detected events (paginated)
GET  /events/{project_id}/{event_id}    — single event detail
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    AnomalyDetail,
    DetectedEventSummary,
    KBMatchResult,
)
from app.services.monitor import Monitor

logger = logging.getLogger(__name__)

router = APIRouter(tags=["analysis"])

# Singleton monitor (stateless; safe to reuse across requests)
_monitor = Monitor()


# ---------------------------------------------------------------------------
# Analysis endpoint
# ---------------------------------------------------------------------------


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    body: AnalyzeRequest, db: AsyncSession = Depends(get_db)
) -> AnalyzeResponse:
    """
    Run the full RCA analysis pipeline for a single observation.

    Returns a structured report with anomaly score, event classification,
    knowledge-base matches, contributing attributes, and an LLM-generated
    root-cause narrative.
    """
    try:
        response = await _monitor.analyze(
            project_id=body.project_id,
            observation=body.observation,
            db_session=db,
        )
        return response
    except Exception as exc:
        logger.error("analyze endpoint error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {exc}",
        ) from exc


# ---------------------------------------------------------------------------
# Events endpoints
# ---------------------------------------------------------------------------


@router.get("/events/{project_id}", response_model=list[DetectedEventSummary])
async def list_events(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[DetectedEventSummary]:
    """
    List detected events for a project, latest first.

    Supports pagination via ``page`` and ``page_size`` query parameters.
    """
    offset = (page - 1) * page_size
    try:
        result = await db.execute(
            text(
                """
                SELECT
                    e.id,
                    e.timestamp,
                    e.source_id,
                    e.event_type,
                    e.anomaly_score,
                    e.rca_confidence,
                    e.status
                FROM detected_events e
                JOIN projects p ON e.project_id = p.id
                WHERE p.name = :name OR p.id::text = :pid
                ORDER BY e.timestamp DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"name": project_id, "pid": project_id, "limit": page_size, "offset": offset},
        )
        rows = result.mappings().all()
        return [
            DetectedEventSummary(
                id=str(r["id"]),
                timestamp=r["timestamp"],
                source_id=r.get("source_id"),
                event_type=r["event_type"],
                anomaly_score=float(r.get("anomaly_score") or 0.0),
                rca_confidence=r.get("rca_confidence"),
                status=r["status"],
            )
            for r in rows
        ]
    except Exception as exc:
        logger.error("list_events error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve events",
        ) from exc


@router.get("/events/{project_id}/{event_id}", response_model=AnalyzeResponse)
async def get_event(
    project_id: str,
    event_id: str,
    db: AsyncSession = Depends(get_db),
) -> AnalyzeResponse:
    """
    Get full details for a single detected event.

    Returns the same schema as POST /analyze for consistency.
    """
    try:
        result = await db.execute(
            text(
                """
                SELECT e.*
                FROM detected_events e
                JOIN projects p ON e.project_id = p.id
                WHERE e.id = :event_id
                  AND (p.name = :name OR p.id::text = :pid)
                """
            ),
            {"event_id": event_id, "name": project_id, "pid": project_id},
        )
        row = result.mappings().first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Event '{event_id}' not found in project '{project_id}'",
            )

        # Parse stored JSONB fields
        top_k_raw = _parse_json(row.get("top_k_matches"), [])
        anomaly_details_raw = _parse_json(row.get("anomaly_details"), [])
        contributing = _parse_json(row.get("contributing_attributes"), {})
        rca_actions = _parse_json(row.get("rca_actions"), [])

        top_k_matches = [
            KBMatchResult(
                kb_id=str(m.get("id", "")),
                label=str(m.get("label", "")),
                score=float(m.get("score", 0.0)),
                description=m.get("description"),
            )
            for m in top_k_raw
        ]

        best_match: KBMatchResult | None = top_k_matches[0] if top_k_matches else None
        best_km_id = str(row.get("best_kb_match_id") or "")
        if best_km_id and top_k_matches:
            # Prefer the stored best_kb_match_id
            for m in top_k_matches:
                if m.kb_id == best_km_id:
                    best_match = m
                    break

        detector_results = [
            AnomalyDetail(
                detector=d.get("detector", "unknown"),
                score=float(d.get("score", 0.0)),
                is_anomaly=bool(d.get("is_anomaly", False)),
                details=d.get("details", {}),
            )
            for d in anomaly_details_raw
        ]

        rca_conf = row.get("rca_confidence") or "LOW"
        if rca_conf not in ("HIGH", "MEDIUM", "LOW"):
            rca_conf = "LOW"

        return AnalyzeResponse(
            event_id=str(row["id"]),
            event_type=row["event_type"],
            anomaly_score=float(row.get("anomaly_score") or 0.0),
            best_match=best_match,
            top_k_matches=top_k_matches,
            contributing_attributes=contributing,
            rca_narrative=str(row.get("rca_narrative") or ""),
            rca_confidence=rca_conf,
            rca_actions=rca_actions,
            detector_results=detector_results,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_event error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve event",
        ) from exc


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_json(value, default):
    """Parse a JSONB value that may be a string, dict, list, or None."""
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default
