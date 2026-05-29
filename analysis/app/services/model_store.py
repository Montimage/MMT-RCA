"""
Singleton model store.

Holds trained AnomalyDetector instances, the SimilarityEngine, and the
LLMSynthesizer, all keyed per project.  Provides thread-safe (asyncio-safe)
access and supports online retraining.
"""

from __future__ import annotations

import logging
from typing import Any

from app.config import get_settings
from app.detectors.base import AnomalyDetector
from app.detectors.isolation_forest import IsolationForestDetector
from app.detectors.statistical import StatisticalDetector
from app.llm.ollama_client import OllamaClient
from app.llm.prompt_builder import PromptBuilder
from app.llm.synthesizer import LLMSynthesizer
from app.similarity.engine import SimilarityEngine

logger = logging.getLogger(__name__)


def _make_default_detectors() -> list[AnomalyDetector]:
    """Return a fresh, untrained set of detectors."""
    return [
        StatisticalDetector(threshold=3.0),
        IsolationForestDetector(contamination=0.1, random_state=42, threshold=0.6),
    ]


class ModelStore:
    """
    Singleton store for all runtime ML components.

    Usage::

        await ModelStore.initialize()
        detectors = ModelStore.get_detectors("my_project")
        engine    = ModelStore.get_similarity_engine()
        synth     = ModelStore.get_synthesizer()
    """

    _detectors: dict[str, list[AnomalyDetector]] = {}
    _similarity_engine: SimilarityEngine | None = None
    _ollama_client: OllamaClient | None = None
    _synthesizer: LLMSynthesizer | None = None
    _initialized: bool = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @classmethod
    async def initialize(cls, db_session=None) -> None:
        """Instantiate shared components and auto-retrain from DB if available."""
        if cls._initialized:
            return

        settings = get_settings()

        cls._similarity_engine = SimilarityEngine()
        cls._ollama_client = OllamaClient(
            base_url=settings.OLLAMA_URL,
            model=settings.OLLAMA_MODEL,
        )
        cls._synthesizer = LLMSynthesizer(
            client=cls._ollama_client,
            prompt_builder=PromptBuilder(),
        )
        cls._initialized = True
        logger.info(
            "ModelStore initialised (ollama_url=%s, model=%s)",
            settings.OLLAMA_URL,
            settings.OLLAMA_MODEL,
        )

        # Auto-retrain from DB normal baseline if available
        if db_session is not None:
            await cls._auto_retrain_from_db(db_session)

    @classmethod
    async def _auto_retrain_from_db(cls, db_session) -> None:
        """Load NORMAL observations from detected_events and retrain detectors."""
        try:
            from sqlalchemy import text
            import json
            result = await db_session.execute(
                text(
                    """
                    SELECT de.raw_attributes, de.project_id, p.name as project_name
                    FROM detected_events de
                    JOIN projects p ON de.project_id = p.id
                    WHERE de.raw_attributes IS NOT NULL
                      AND de.event_type = 'NORMAL'
                    ORDER BY de.timestamp DESC
                    LIMIT 500
                    """
                )
            )
            rows = result.mappings().all()
            if not rows:
                logger.info("Auto-retrain: no NORMAL observations in DB yet")
                return

            # Group by project
            by_project: dict[str, list[dict]] = {}
            for row in rows:
                pname = str(row["project_name"])
                attrs = row["raw_attributes"]
                if isinstance(attrs, str):
                    attrs = json.loads(attrs)
                if isinstance(attrs, dict):
                    by_project.setdefault(pname, []).append(attrs)

            for project_name, obs_list in by_project.items():
                await cls.retrain_detectors(project_name, obs_list)
                logger.info(
                    "Auto-retrained detectors for project '%s' from %d DB observations",
                    project_name, len(obs_list),
                )
        except Exception as exc:
            logger.warning("Auto-retrain from DB failed (non-critical): %s", exc)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    @classmethod
    def get_detectors(cls, project_id: str) -> list[AnomalyDetector]:
        """
        Return the trained detectors for a project.

        If no detectors have been trained for this project yet, a fresh set
        of untrained detectors is returned (they will skip scoring gracefully).
        """
        if project_id not in cls._detectors:
            logger.debug(
                "No trained detectors for project '%s'; using untrained defaults",
                project_id,
            )
            cls._detectors[project_id] = _make_default_detectors()
        return cls._detectors[project_id]

    @classmethod
    def get_similarity_engine(cls) -> SimilarityEngine:
        if cls._similarity_engine is None:
            cls._similarity_engine = SimilarityEngine()
        return cls._similarity_engine

    @classmethod
    def get_synthesizer(cls) -> LLMSynthesizer:
        if cls._synthesizer is None:
            raise RuntimeError("ModelStore not initialized; call ModelStore.initialize() first")
        return cls._synthesizer

    @classmethod
    def get_ollama_client(cls) -> OllamaClient:
        if cls._ollama_client is None:
            raise RuntimeError("ModelStore not initialized; call ModelStore.initialize() first")
        return cls._ollama_client

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    @classmethod
    async def retrain_detectors(
        cls,
        project_id: str,
        observations: list[dict[str, Any]],
    ) -> None:
        """
        Re-fit all detectors for a project with updated observation data.

        Parameters
        ----------
        project_id:
            The project to retrain.
        observations:
            List of {attr_name: float} dicts (raw or normalised).
        """
        if not observations:
            logger.warning(
                "retrain_detectors called with empty observations for project '%s'",
                project_id,
            )
            return

        detectors = _make_default_detectors()
        for detector in detectors:
            try:
                detector.fit(observations)
                logger.info(
                    "Detector '%s' retrained for project '%s' on %d samples",
                    detector.name,
                    project_id,
                    len(observations),
                )
            except Exception as exc:
                logger.error(
                    "Failed to train detector '%s' for project '%s': %s",
                    detector.name,
                    project_id,
                    exc,
                )

        cls._detectors[project_id] = detectors
        logger.info(
            "ModelStore: %d detectors retrained for project '%s'",
            len(detectors),
            project_id,
        )
