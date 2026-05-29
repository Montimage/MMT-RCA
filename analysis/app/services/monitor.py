"""
Monitor service.

Orchestrates the full analysis pipeline for a single incoming observation:
  1. Load KB entries from DB.
  2. Load / select NormProfile.
  3. Normalise the observation.
  4. Run anomaly detectors.
  5. Run similarity search.
  6. Compute SHAP attribution.
  7. Fuse evidence.
  8. Synthesize RCA narrative via LLM.
  9. Persist detected_event to DB.
 10. Return AnalyzeResponse.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.fusion.evidence_fusion import EvidenceFusion
from app.models.schemas import (
    AnalyzeResponse,
    AnomalyDetail,
    KBMatchResult,
    ObservationIn,
)
from app.services.model_store import ModelStore
from app.similarity.normalizer import NormProfile

logger = logging.getLogger(__name__)


class Monitor:
    """Runs the end-to-end analysis pipeline for a single observation."""

    def __init__(self) -> None:
        settings = get_settings()
        self._fusion = EvidenceFusion(
            similarity_threshold=settings.SIMILARITY_THRESHOLD,
            anomaly_threshold=settings.ANOMALY_THRESHOLD,
        )
        self._top_k = settings.TOP_K

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    @staticmethod
    async def _update_narrative(event_id: str, rca_narrative: str,
                                rca_confidence: str, rca_actions: list) -> None:
        """Background update: write LLM narrative to the already-saved event."""
        from app.db.database import _get_session_factory
        session_factory = _get_session_factory()
        async with session_factory() as s:
            try:
                await s.execute(
                    text(
                        """
                        UPDATE detected_events
                        SET rca_narrative=:n, rca_confidence=:c,
                            rca_actions=CAST(:a AS jsonb)
                        WHERE id=:id
                        """
                    ),
                    {"n": rca_narrative, "c": rca_confidence,
                     "a": json.dumps(rca_actions), "id": event_id},
                )
                await s.commit()
            except Exception as exc:
                logger.debug("Narrative update failed for event %s: %s", event_id, exc)

    async def analyze(
        self,
        project_id: str,
        observation: ObservationIn,
        db_session: AsyncSession,
    ) -> AnalyzeResponse:
        """
        Run the full analysis pipeline and return a structured RCA report.
        """
        event_id = str(uuid.uuid4())
        logger.info(
            "Monitor.analyze: event_id=%s project=%s source=%s",
            event_id,
            project_id,
            observation.source_id,
        )

        # --- 1. Load project info ---
        project_desc = await self._load_project_description(project_id, db_session)

        # --- 2. Load KB entries ---
        kb_entries = await self._load_kb_entries(project_id, db_session)
        logger.debug("Loaded %d KB entries for project '%s'", len(kb_entries), project_id)

        # --- 3. Load NormProfile ---
        norm_profile = await self._load_norm_profile(project_id, db_session)

        # --- 4. Normalise observation ---
        raw_attributes = dict(observation.attributes)
        if norm_profile is not None:
            normalised_attributes = norm_profile.normalize(raw_attributes)
        else:
            # No profile available: use raw values (already float)
            normalised_attributes = {k: float(v) for k, v in raw_attributes.items()}
            logger.debug("No NormProfile found; using raw attribute values")

        # --- 5. Run detectors ---
        detectors = ModelStore.get_detectors(project_id)
        detector_results: list[dict[str, Any]] = []
        for detector in detectors:
            try:
                score, is_anomaly, details = detector.score(normalised_attributes)
                detector_results.append(
                    {
                        "detector": detector.name,
                        "score": float(score),
                        "is_anomaly": bool(is_anomaly),
                        "details": details,
                    }
                )
            except Exception as exc:
                logger.warning("Detector '%s' failed: %s", detector.name, exc)

        # --- 6. Run similarity search ---
        sim_engine = ModelStore.get_similarity_engine()
        top_k_raw: list[dict[str, Any]] = []
        if kb_entries:
            try:
                top_k_raw = sim_engine.top_k(
                    normalised_attributes,
                    kb_entries,
                    k=self._top_k,
                )
            except Exception as exc:
                logger.warning("Similarity search failed: %s", exc)
        else:
            logger.debug("No KB entries; skipping similarity search")

        # --- 7. SHAP attribution ---
        shap_values: dict[str, float] = {}
        best_kb_vec: dict[str, float] | None = None
        if top_k_raw:
            best_entry = kb_entries[0] if kb_entries else None
            # Find the actual KB entry that matches the top result
            best_id = top_k_raw[0].get("id")
            for entry in kb_entries:
                if str(entry.get("id")) == best_id:
                    best_kb_vec = entry.get("feature_vector") or {}
                    break

            if best_kb_vec:
                try:
                    shap_values = sim_engine.shap_attribution(
                        normalised_attributes, best_kb_vec
                    )
                except Exception as exc:
                    logger.warning("SHAP attribution failed: %s", exc)

        # --- 8. Fuse evidence ---
        fused = self._fusion.fuse(detector_results, top_k_raw, shap_values)

        # --- 9. LLM synthesis — fired as a background task so we don't hold
        #        the DB connection while waiting for Ollama (prevents pool exhaustion)
        rca_narrative = ""
        rca_confidence = "LOW"
        rca_actions: list[str] = []

        if fused["is_anomaly"]:
            synthesizer = ModelStore.get_synthesizer()
            evidence = {
                "anomaly_score": fused["overall_anomaly_score"],
                "is_anomaly": fused["is_anomaly"],
                "event_type": fused["event_type"],
                "anomaly_details": detector_results,
                "shap_values": shap_values,
                "best_match": fused["best_match"],
                "top_k_matches": top_k_raw,
                "project_description": project_desc,
                "timestamp": observation.timestamp.isoformat(),
                "source_id": observation.source_id,
                "raw_attributes": raw_attributes,
            }

            async def _run_llm_bg(eid: str, ev: dict) -> None:
                try:
                    result = await synthesizer.synthesize(ev)
                    await Monitor._update_narrative(
                        eid,
                        result.get("root_cause", ""),
                        result.get("confidence", "LOW"),
                        result.get("actions", []),
                    )
                except Exception as exc:
                    logger.debug("Background LLM synthesis failed: %s", exc)

            asyncio.create_task(_run_llm_bg(event_id, evidence))

        # --- 10. Persist to raw_observations (for learning phase) ---
        try:
            await self._save_raw_observation(
                project_id=project_id,
                observation=observation,
                raw_attributes=raw_attributes,
                db_session=db_session,
            )
        except Exception as exc:
            logger.debug("Failed to save raw observation (non-critical): %s", exc)

        # --- 11. Persist detected event ---
        best_match_id: str | None = None
        best_sim_score: float | None = None
        if fused["best_match"]:
            best_match_id = fused["best_match"].get("id")
            best_sim_score = fused["best_match"].get("score")

        try:
            await self._save_event(
                event_id=event_id,
                project_id=project_id,
                observation=observation,
                fused=fused,
                shap_values=shap_values,
                detector_results=detector_results,
                top_k_raw=top_k_raw,
                best_match_id=best_match_id,
                best_sim_score=best_sim_score,
                rca_narrative=rca_narrative,
                rca_confidence=rca_confidence,
                rca_actions=rca_actions,
                raw_attributes=raw_attributes,
                db_session=db_session,
            )
        except Exception as exc:
            logger.error("Failed to persist detected event %s: %s", event_id, exc)

        # --- Build response ---
        best_match_schema: KBMatchResult | None = None
        if fused["best_match"]:
            bm = fused["best_match"]
            best_match_schema = KBMatchResult(
                kb_id=str(bm.get("id", "")),
                label=str(bm.get("label", "")),
                score=float(bm.get("score", 0.0)),
                description=bm.get("description"),
            )

        top_k_schema = [
            KBMatchResult(
                kb_id=str(m.get("id", "")),
                label=str(m.get("label", "")),
                score=float(m.get("score", 0.0)),
                description=m.get("description"),
            )
            for m in top_k_raw
        ]

        detector_results_schema = [
            AnomalyDetail(
                detector=d["detector"],
                score=float(d["score"]),
                is_anomaly=bool(d["is_anomaly"]),
                details=d.get("details", {}),
            )
            for d in detector_results
        ]

        return AnalyzeResponse(
            event_id=event_id,
            event_type=fused["event_type"],
            anomaly_score=fused["overall_anomaly_score"],
            best_match=best_match_schema,
            top_k_matches=top_k_schema,
            contributing_attributes=fused["contributing_attributes"],
            rca_narrative=rca_narrative,
            rca_confidence=rca_confidence,
            rca_actions=rca_actions,
            detector_results=detector_results_schema,
        )

    # ------------------------------------------------------------------
    # DB helpers
    # ------------------------------------------------------------------

    async def _load_project_description(
        self, project_id: str, db_session: AsyncSession
    ) -> str | None:
        """Load project description by name or UUID."""
        try:
            # Try by name first (common case for "default")
            result = await db_session.execute(
                text("SELECT description FROM projects WHERE name = :name OR id::text = :id"),
                {"name": project_id, "id": project_id},
            )
            row = result.mappings().first()
            return str(row["description"]) if row and row.get("description") else None
        except Exception as exc:
            logger.debug("Could not load project description: %s", exc)
            return None

    async def _load_kb_entries(
        self, project_id: str, db_session: AsyncSession
    ) -> list[dict[str, Any]]:
        """Load all KB entries for a project."""
        try:
            result = await db_session.execute(
                text(
                    """
                    SELECT k.id, k.label, k.description, k.event_type,
                           k.feature_vector, k.feature_names, k.confidence, k.tags
                    FROM kb_entries k
                    JOIN projects p ON k.project_id = p.id
                    WHERE p.name = :name OR p.id::text = :pid
                    ORDER BY k.created_at DESC
                    """
                ),
                {"name": project_id, "pid": project_id},
            )
            rows = result.mappings().all()
            entries = []
            for row in rows:
                entry = dict(row)
                fv = entry.get("feature_vector")
                if isinstance(fv, str):
                    fv = json.loads(fv)
                entry["feature_vector"] = fv or {}
                entries.append(entry)
            return entries
        except Exception as exc:
            logger.warning("Could not load KB entries for project '%s': %s", project_id, exc)
            return []

    async def _load_norm_profile(
        self, project_id: str, db_session: AsyncSession
    ) -> NormProfile | None:
        """
        Load the most recent NormProfile for the project from NORMAL sessions.
        Falls back to any available profile.
        """
        try:
            result = await db_session.execute(
                text(
                    """
                    SELECT np.per_attribute
                    FROM norm_profiles np
                    JOIN learning_sessions ls ON np.session_id = ls.id
                    JOIN projects p ON np.project_id = p.id
                    WHERE (p.name = :name OR p.id::text = :pid)
                      AND ls.status = 'DONE'
                    ORDER BY
                      (CASE WHEN ls.event_type = 'NORMAL' THEN 0 ELSE 1 END),
                      np.created_at DESC
                    LIMIT 1
                    """
                ),
                {"name": project_id, "pid": project_id},
            )
            row = result.mappings().first()
            if row is None:
                return None

            per_attr = row["per_attribute"]
            if isinstance(per_attr, str):
                per_attr = json.loads(per_attr)
            return NormProfile.from_dict({"per_attribute": per_attr})
        except Exception as exc:
            logger.debug("Could not load NormProfile: %s", exc)
            return None

    async def _save_raw_observation(
        self,
        *,
        project_id: str,
        observation: ObservationIn,
        raw_attributes: dict[str, float],
        db_session: AsyncSession,
    ) -> None:
        """Write incoming observation to raw_observations for the learning pipeline."""
        proj_result = await db_session.execute(
            text("SELECT id FROM projects WHERE name = :name OR id::text = :pid"),
            {"name": project_id, "pid": project_id},
        )
        proj_row = proj_result.mappings().first()
        if proj_row is None:
            return
        proj_uuid = str(proj_row["id"])
        await db_session.execute(
            text(
                """
                INSERT INTO raw_observations (id, project_id, timestamp, source_id, attributes)
                VALUES (gen_random_uuid(), :project_id, :timestamp, :source_id,
                        CAST(:attributes AS jsonb))
                """
            ),
            {
                "project_id": proj_uuid,
                "timestamp": observation.timestamp,
                "source_id": observation.source_id,
                "attributes": json.dumps(raw_attributes),
            },
        )

    async def _save_event(
        self,
        *,
        event_id: str,
        project_id: str,
        observation: ObservationIn,
        fused: dict[str, Any],
        shap_values: dict[str, float],
        detector_results: list[dict[str, Any]],
        top_k_raw: list[dict[str, Any]],
        best_match_id: str | None,
        best_sim_score: float | None,
        rca_narrative: str,
        rca_confidence: str,
        rca_actions: list[str],
        raw_attributes: dict[str, float],
        db_session: AsyncSession,
    ) -> None:
        """Persist the detected event to TimescaleDB."""
        # Resolve project UUID from project name
        proj_result = await db_session.execute(
            text("SELECT id FROM projects WHERE name = :name OR id::text = :pid"),
            {"name": project_id, "pid": project_id},
        )
        proj_row = proj_result.mappings().first()
        if proj_row is None:
            logger.warning("Project '%s' not found; cannot save event", project_id)
            return
        proj_uuid = str(proj_row["id"])

        await db_session.execute(
            text(
                """
                INSERT INTO detected_events (
                    id, project_id, timestamp, source_id,
                    anomaly_score, event_type,
                    best_kb_match_id, best_similarity_score, top_k_matches,
                    anomaly_details, shap_values, contributing_attributes,
                    rca_narrative, rca_confidence, rca_actions,
                    raw_attributes
                ) VALUES (
                    :id, :project_id, :timestamp, :source_id,
                    :anomaly_score, :event_type,
                    :best_kb_match_id, :best_similarity_score, CAST(:top_k_matches AS jsonb),
                    CAST(:anomaly_details AS jsonb), CAST(:shap_values AS jsonb),
                    CAST(:contributing_attributes AS jsonb),
                    :rca_narrative, :rca_confidence, CAST(:rca_actions AS jsonb),
                    CAST(:raw_attributes AS jsonb)
                )
                """
            ),
            {
                "id": event_id,
                "project_id": proj_uuid,
                "timestamp": observation.timestamp,
                "source_id": observation.source_id,
                "anomaly_score": fused["overall_anomaly_score"],
                "event_type": fused["event_type"],
                "best_kb_match_id": best_match_id,
                "best_similarity_score": best_sim_score,
                "top_k_matches": json.dumps(top_k_raw),
                "anomaly_details": json.dumps(detector_results),
                "shap_values": json.dumps(shap_values),
                "contributing_attributes": json.dumps(fused["contributing_attributes"]),
                "rca_narrative": rca_narrative,
                "rca_confidence": rca_confidence if rca_confidence in ("HIGH", "MEDIUM", "LOW") else "LOW",
                "rca_actions": json.dumps(rca_actions),
                "raw_attributes": json.dumps(raw_attributes),
            },
        )
        logger.debug("Detected event %s persisted", event_id)
