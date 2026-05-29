"""
Learning service.

Processes a completed learning session: extracts observations, computes
a NormProfile, builds a KB entry (normalised mean feature vector), persists
everything to the database, and triggers detector retraining.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.similarity.normalizer import NormProfile
from app.services.model_store import ModelStore

logger = logging.getLogger(__name__)


class Learner:
    """Processes learning sessions and builds knowledge-base entries."""

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def process_session(
        self,
        session_id: str,
        db_session: AsyncSession,
    ) -> dict[str, Any]:
        """
        Process a completed learning session end-to-end.

        Steps
        -----
        1. Load the session row from DB.
        2. Load all raw_observations within the session window.
        3. Compute NormProfile.
        4. Compute the normalised mean feature vector (the KB entry).
        5. Persist NormProfile to DB.
        6. Persist KB entry to DB.
        7. Update session status to DONE.
        8. Retrain detectors for the project.

        Returns
        -------
        dict
            {kb_entry_id, norm_profile_id, observation_count}
        """
        logger.info("Learner.process_session: session_id=%s", session_id)

        # --- 1. Load session ---
        session_row = await self._load_session(session_id, db_session)
        if session_row is None:
            raise ValueError(f"Session {session_id} not found")

        project_id = str(session_row["project_id"])
        label = str(session_row["label"])
        description = session_row.get("description")
        event_type = str(session_row.get("event_type", "INCIDENT"))
        tags = list(session_row.get("tags") or [])
        started_at: datetime = session_row["started_at"]
        ended_at: datetime | None = session_row.get("ended_at")

        if ended_at is None:
            ended_at = datetime.now(timezone.utc)
            logger.debug("Session %s has no ended_at; using now()", session_id)

        # Update to PROCESSING
        await self._update_session_status(session_id, "PROCESSING", db_session)

        try:
            # --- 2. Load observations ---
            raw_observations = await self._load_observations(
                project_id, started_at, ended_at, db_session
            )
            observation_count = len(raw_observations)
            logger.info(
                "Loaded %d observations for session %s", observation_count, session_id
            )

            if observation_count == 0:
                logger.warning("No observations found for session %s", session_id)
                await self._update_session_status(session_id, "ERROR", db_session)
                return {"kb_entry_id": None, "norm_profile_id": None, "observation_count": 0}

            # Extract attribute dicts
            attr_dicts: list[dict[str, float]] = [
                obs["attributes"] for obs in raw_observations if obs.get("attributes")
            ]

            # --- 3. Compute NormProfile ---
            # For NORMAL sessions: build a new profile from this session's data.
            # For INCIDENT sessions: re-use the existing NORMAL baseline profile so
            # that KB vectors for anomalies are comparable to monitoring observations.
            if event_type == "NORMAL":
                norm_profile = NormProfile.from_observations(attr_dicts)
                profile_source = "new"
            else:
                norm_profile = await self._load_normal_norm_profile(
                    project_id, db_session
                )
                if norm_profile is None:
                    logger.warning(
                        "No NORMAL NormProfile found for project '%s'; "
                        "building profile from incident data (suboptimal)",
                        project_id,
                    )
                    norm_profile = NormProfile.from_observations(attr_dicts)
                    profile_source = "incident_fallback"
                else:
                    profile_source = "normal_baseline"
                    logger.info(
                        "Using NORMAL baseline NormProfile for INCIDENT session %s",
                        session_id,
                    )

            # --- 4. Compute normalised mean feature vector ---
            normalised_vecs = [norm_profile.normalize(attrs) for attrs in attr_dicts]
            feature_vector = self._mean_vector(normalised_vecs)
            feature_names = sorted(feature_vector.keys())

            # --- 5. Persist NormProfile (only for NORMAL sessions) ---
            norm_profile_id: str | None = None
            if event_type == "NORMAL" or profile_source == "incident_fallback":
                norm_profile_id = str(uuid.uuid4())
                await db_session.execute(
                    text(
                        """
                        INSERT INTO norm_profiles (id, session_id, project_id, per_attribute)
                        VALUES (:id, :session_id, :project_id, CAST(:per_attribute AS jsonb))
                        """
                    ),
                    {
                        "id": norm_profile_id,
                        "session_id": session_id,
                        "project_id": project_id,
                        "per_attribute": _jsonb(norm_profile.to_dict()["per_attribute"]),
                    },
                )
                logger.info("NormProfile %s saved (source=%s)", norm_profile_id, profile_source)
            else:
                # Reuse the existing normal profile ID from DB
                result_np = await db_session.execute(
                    text(
                        """
                        SELECT np.id FROM norm_profiles np
                        JOIN learning_sessions ls ON np.session_id = ls.id
                        JOIN projects p ON np.project_id = p.id
                        WHERE (p.id::text = :pid OR p.name = :pname)
                          AND ls.event_type = 'NORMAL' AND ls.status = 'DONE'
                        ORDER BY np.created_at DESC LIMIT 1
                        """
                    ),
                    {"pid": project_id, "pname": project_id},
                )
                row_np = result_np.mappings().first()
                norm_profile_id = str(row_np["id"]) if row_np else None
                logger.info("Reusing existing NormProfile %s for incident KB entry", norm_profile_id)

            # --- 6. Persist KB entry ---
            kb_entry_id = str(uuid.uuid4())
            await db_session.execute(
                text(
                    """
                    INSERT INTO kb_entries (
                        id, project_id, session_id, label, description,
                        event_type, feature_vector, norm_profile_id,
                        feature_names, confidence, tags
                    ) VALUES (
                        :id, :project_id, :session_id, :label, :description,
                        :event_type, CAST(:feature_vector AS jsonb), :norm_profile_id,
                        :feature_names, :confidence, :tags
                    )
                    """
                ),
                {
                    "id": kb_entry_id,
                    "project_id": project_id,
                    "session_id": session_id,
                    "label": label,
                    "description": description,
                    "event_type": event_type,
                    "feature_vector": _jsonb(feature_vector),
                    "norm_profile_id": norm_profile_id,
                    "feature_names": feature_names,
                    "confidence": observation_count,
                    "tags": tags,
                },
            )
            logger.info("KB entry %s saved (label='%s')", kb_entry_id, label)

            # --- 7. Update session ---
            await db_session.execute(
                text(
                    """
                    UPDATE learning_sessions
                    SET status = 'DONE', observation_count = :obs_count
                    WHERE id = :id
                    """
                ),
                {"obs_count": observation_count, "id": session_id},
            )

            await db_session.commit()

            # --- 8. Retrain detectors ---
            try:
                await ModelStore.retrain_detectors(project_id, attr_dicts)
            except Exception as exc:
                logger.error("Detector retraining failed for project %s: %s", project_id, exc)

            logger.info(
                "Learner.process_session complete: session=%s kb_entry=%s norm_profile=%s obs=%d",
                session_id,
                kb_entry_id,
                norm_profile_id,
                observation_count,
            )
            return {
                "kb_entry_id": kb_entry_id,
                "norm_profile_id": norm_profile_id,
                "observation_count": observation_count,
            }

        except Exception as exc:
            logger.error("Error processing session %s: %s", session_id, exc)
            try:
                await self._update_session_status(session_id, "ERROR", db_session)
                await db_session.commit()
            except Exception:
                pass
            raise

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _load_session(
        self, session_id: str, db_session: AsyncSession
    ) -> dict[str, Any] | None:
        result = await db_session.execute(
            text("SELECT * FROM learning_sessions WHERE id = :id"),
            {"id": session_id},
        )
        row = result.mappings().first()
        return dict(row) if row else None

    async def _load_observations(
        self,
        project_id: str,
        started_at: datetime,
        ended_at: datetime,
        db_session: AsyncSession,
    ) -> list[dict[str, Any]]:
        # Primary: raw_observations (written by collector if configured)
        result = await db_session.execute(
            text(
                """
                SELECT id, timestamp, source_id, attributes
                FROM raw_observations
                WHERE project_id = :project_id
                  AND timestamp >= :started_at
                  AND timestamp <= :ended_at
                ORDER BY timestamp ASC
                """
            ),
            {"project_id": project_id, "started_at": started_at, "ended_at": ended_at},
        )
        rows = [dict(r) for r in result.mappings().all()]

        if rows:
            return rows

        # Fallback: detected_events.raw_attributes (written by /analyze endpoint)
        logger.info(
            "No raw_observations found — falling back to detected_events.raw_attributes"
        )
        result2 = await db_session.execute(
            text(
                """
                SELECT id, timestamp, source_id, raw_attributes AS attributes
                FROM detected_events
                WHERE project_id = :project_id
                  AND timestamp >= :started_at
                  AND timestamp <= :ended_at
                  AND raw_attributes IS NOT NULL
                ORDER BY timestamp ASC
                """
            ),
            {"project_id": project_id, "started_at": started_at, "ended_at": ended_at},
        )
        rows2 = []
        for r in result2.mappings().all():
            row = dict(r)
            import json
            if isinstance(row.get("attributes"), str):
                row["attributes"] = json.loads(row["attributes"])
            rows2.append(row)
        return rows2

    async def _load_normal_norm_profile(
        self, project_id: str, db_session: AsyncSession
    ) -> NormProfile | None:
        """Load the most recent NORMAL NormProfile for a project."""
        try:
            import json as _json
            result = await db_session.execute(
                text(
                    """
                    SELECT np.per_attribute FROM norm_profiles np
                    JOIN learning_sessions ls ON np.session_id = ls.id
                    JOIN projects p ON np.project_id = p.id
                    WHERE (p.id::text = :pid OR p.name = :pname)
                      AND ls.event_type = 'NORMAL' AND ls.status = 'DONE'
                    ORDER BY np.created_at DESC LIMIT 1
                    """
                ),
                {"pid": project_id, "pname": project_id},
            )
            row = result.mappings().first()
            if row is None:
                return None
            per_attr = row["per_attribute"]
            if isinstance(per_attr, str):
                per_attr = _json.loads(per_attr)
            return NormProfile.from_dict({"per_attribute": per_attr})
        except Exception as exc:
            logger.warning("Could not load NORMAL NormProfile: %s", exc)
            return None

    async def _update_session_status(
        self,
        session_id: str,
        status: str,
        db_session: AsyncSession,
    ) -> None:
        await db_session.execute(
            text("UPDATE learning_sessions SET status = :status WHERE id = :id"),
            {"status": status, "id": session_id},
        )

    def _mean_vector(self, vectors: list[dict[str, float]]) -> dict[str, float]:
        """Compute the per-attribute mean across all normalised vectors."""
        if not vectors:
            return {}
        all_keys: set[str] = set()
        for v in vectors:
            all_keys.update(v.keys())

        result: dict[str, float] = {}
        for key in all_keys:
            values = [v.get(key, 0.0) for v in vectors]
            result[key] = sum(values) / len(values)
        return result


def _jsonb(obj: Any) -> str:
    """Serialise to JSON string for asyncpg / SQLAlchemy text queries."""
    import json
    return json.dumps(obj)
