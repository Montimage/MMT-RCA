"""
Evidence fusion module.

Combines outputs from multiple anomaly detectors and similarity search
into a single, coherent evidence dict that drives the LLM synthesizer
and the final AnalyzeResponse.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Detector weight mapping  (detector name → weight)
_DETECTOR_WEIGHTS: dict[str, float] = {
    "isolation_forest": 0.6,
    "statistical_zscore": 0.4,
}
_DEFAULT_WEIGHT = 0.5


class EvidenceFusion:
    """
    Fuses anomaly detection and similarity search results into a single
    evidence dict consumed by the LLM synthesizer and the response builder.
    """

    def __init__(
        self,
        similarity_threshold: float = 0.75,
        anomaly_threshold: float = 0.60,
        top_contributing: int = 5,
    ) -> None:
        """
        Parameters
        ----------
        similarity_threshold:
            Minimum similarity score for a KB match to classify as "KNOWN".
        anomaly_threshold:
            Minimum fused anomaly score to consider an observation anomalous.
        top_contributing:
            Number of top SHAP attributes to retain in contributing_attributes.
        """
        self.similarity_threshold = similarity_threshold
        self.anomaly_threshold = anomaly_threshold
        self.top_contributing = top_contributing

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def fuse(
        self,
        detector_results: list[dict[str, Any]],
        similarity_results: list[dict[str, Any]],
        shap_values: dict[str, float],
    ) -> dict[str, Any]:
        """
        Combine detector and similarity evidence into a unified result.

        Parameters
        ----------
        detector_results:
            List of per-detector dicts, each with keys:
            ``detector`` (str), ``score`` (float), ``is_anomaly`` (bool),
            ``details`` (dict).
        similarity_results:
            Top-k KB matches sorted by descending score.
            Each has ``id``, ``label``, ``score``, ``description``.
        shap_values:
            SHAP attribution dict {attr_name: contribution_fraction}.

        Returns
        -------
        dict
            Unified evidence with keys:
            - overall_anomaly_score (float)
            - is_anomaly (bool)
            - event_type (str)
            - contributing_attributes (dict[str, float])
            - best_match (dict | None)
            - top_k_matches (list[dict])
            - detector_results (list[dict])
            - shap_values (dict[str, float])
        """
        # --- 1. Weighted anomaly score ---
        overall_anomaly_score = self._compute_weighted_score(detector_results)
        is_anomaly = overall_anomaly_score > self.anomaly_threshold

        # --- 2. Best similarity match ---
        best_match: dict[str, Any] | None = None
        if similarity_results:
            top = similarity_results[0]
            if top.get("score", 0.0) > 0.0:
                best_match = top

        best_score = best_match["score"] if best_match else 0.0

        # --- 3. Classify event type ---
        if is_anomaly and best_score >= self.similarity_threshold:
            event_type = "KNOWN"
        elif is_anomaly:
            event_type = "UNKNOWN"
        else:
            event_type = "NORMAL"

        # --- 4. Top contributing attributes ---
        contributing_attributes = self._top_attributes(shap_values)

        logger.info(
            "EvidenceFusion: anomaly_score=%.3f, is_anomaly=%s, event_type=%s, "
            "best_match_score=%.3f",
            overall_anomaly_score,
            is_anomaly,
            event_type,
            best_score,
        )

        return {
            "overall_anomaly_score": overall_anomaly_score,
            "is_anomaly": is_anomaly,
            "event_type": event_type,
            "contributing_attributes": contributing_attributes,
            "best_match": best_match,
            "top_k_matches": similarity_results,
            "detector_results": detector_results,
            "shap_values": shap_values,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _compute_weighted_score(self, detector_results: list[dict[str, Any]]) -> float:
        """
        Compute a weighted average anomaly score across all detectors.

        Detectors not listed in _DETECTOR_WEIGHTS get a default weight.
        """
        if not detector_results:
            return 0.0

        total_weight = 0.0
        weighted_sum = 0.0

        for det in detector_results:
            name = det.get("detector", "")
            score = float(det.get("score", 0.0))
            weight = _DETECTOR_WEIGHTS.get(name, _DEFAULT_WEIGHT)
            weighted_sum += score * weight
            total_weight += weight

        if total_weight == 0.0:
            return 0.0

        return float(min(weighted_sum / total_weight, 1.0))

    def _top_attributes(self, shap_values: dict[str, float]) -> dict[str, float]:
        """Return the top-N contributing attributes by SHAP value."""
        if not shap_values:
            return {}
        sorted_items = sorted(shap_values.items(), key=lambda kv: kv[1], reverse=True)
        return dict(sorted_items[: self.top_contributing])
