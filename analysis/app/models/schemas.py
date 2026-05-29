"""
Pydantic schemas for request/response validation across the MMT-RCA analysis service.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Observation & Analysis request/response
# ---------------------------------------------------------------------------


class ObservationIn(BaseModel):
    """A single monitoring observation with timestamped metric attributes."""

    timestamp: datetime = Field(..., description="UTC timestamp of the observation")
    source_id: str = Field(..., description="Identifier of the data source or sensor")
    attributes: dict[str, float] = Field(
        ..., description="Named metric attributes with their numeric values"
    )


class AnalyzeRequest(BaseModel):
    """Request body for the /analyze endpoint."""

    project_id: str = Field(default="default", description="Target project identifier")
    observation: ObservationIn


class KBMatchResult(BaseModel):
    """A single knowledge-base entry match from similarity search."""

    kb_id: str
    label: str
    score: float = Field(..., ge=0.0, le=1.0)
    description: str | None = None


class AnomalyDetail(BaseModel):
    """Per-detector anomaly result."""

    detector: str
    score: float = Field(..., ge=0.0, le=1.0)
    is_anomaly: bool
    details: dict = Field(default_factory=dict)


class AnalyzeResponse(BaseModel):
    """Structured RCA report returned for every analysed observation."""

    event_id: str
    event_type: Literal["KNOWN", "UNKNOWN", "NORMAL"]
    anomaly_score: float = Field(..., ge=0.0, le=1.0)
    best_match: KBMatchResult | None = None
    top_k_matches: list[KBMatchResult] = Field(default_factory=list)
    contributing_attributes: dict[str, float] = Field(default_factory=dict)
    rca_narrative: str = ""
    rca_confidence: Literal["HIGH", "MEDIUM", "LOW"] = "LOW"
    rca_actions: list[str] = Field(default_factory=list)
    detector_results: list[AnomalyDetail] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Learning sessions
# ---------------------------------------------------------------------------


class SessionCreate(BaseModel):
    """Request body to start a new learning session."""

    project_id: str
    label: str
    description: str | None = None
    event_type: Literal["NORMAL", "INCIDENT"] = "INCIDENT"
    tags: list[str] = Field(default_factory=list)


class SessionResponse(BaseModel):
    """Lightweight session summary returned to callers."""

    id: str
    status: str
    label: str
    observation_count: int = 0


# ---------------------------------------------------------------------------
# Knowledge-base entries
# ---------------------------------------------------------------------------


class KBEntryCreate(BaseModel):
    """Request body to manually create a KB entry."""

    project_id: str
    label: str
    description: str | None = None
    event_type: str = "INCIDENT"
    tags: list[str] = Field(default_factory=list)
    feature_vector: dict[str, float] = Field(
        ..., description="Normalised feature vector keyed by attribute name"
    )
    feature_names: list[str] = Field(default_factory=list)
    confidence: int = Field(default=0, ge=0)


class KBEntryResponse(BaseModel):
    """KB entry detail returned to callers."""

    id: str
    label: str
    description: str | None = None
    event_type: str
    tags: list[str] = Field(default_factory=list)
    confidence: int
    created_at: datetime


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


class ProjectCreate(BaseModel):
    """Request body to create a new project."""

    name: str
    description: str | None = None
    config: dict = Field(default_factory=dict)


class ProjectResponse(BaseModel):
    """Project summary returned to callers."""

    id: str
    name: str
    description: str | None = None
    config: dict = Field(default_factory=dict)
    created_at: datetime
    kb_entry_count: int = 0
    session_count: int = 0


# ---------------------------------------------------------------------------
# Detected events (pagination)
# ---------------------------------------------------------------------------


class DetectedEventSummary(BaseModel):
    """Summary row for the events list endpoint."""

    id: str
    timestamp: datetime
    source_id: str | None = None
    event_type: Literal["KNOWN", "UNKNOWN", "NORMAL"]
    anomaly_score: float
    rca_confidence: str | None = None
    status: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: Literal["ok", "degraded"]
    db: bool
    ollama: bool
    ollama_model: str
