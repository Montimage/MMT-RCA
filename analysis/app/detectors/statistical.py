"""
Z-score based statistical anomaly detector.

Uses per-attribute mean and standard deviation computed during the fit phase.
An observation is flagged as anomalous if any attribute's absolute z-score
exceeds the configured threshold (default 3.0 sigma).
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from app.detectors.base import AnomalyDetector

logger = logging.getLogger(__name__)


class StatisticalDetector(AnomalyDetector):
    """
    Univariate z-score anomaly detector.

    For each attribute the z-score is computed as:
        z = (x - mean) / stdev

    The overall anomaly score is the maximum absolute z-score normalised
    to [0, 1] using the sigmoid-like mapping: min(max_abs_z / threshold, 1).
    """

    name: str = "statistical_zscore"

    def __init__(self, threshold: float = 3.0) -> None:
        """
        Parameters
        ----------
        threshold:
            Z-score magnitude above which an attribute is considered anomalous.
        """
        self.threshold = threshold
        self._profile: dict[str, dict[str, float]] = {}

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def fit(self, X: list[dict[str, float]]) -> None:
        """
        Compute per-attribute (mean, stdev) from training samples.

        Parameters
        ----------
        X:
            List of {attr_name: float} dicts.
        """
        if not X:
            logger.warning("StatisticalDetector.fit called with empty dataset")
            return

        attr_values: dict[str, list[float]] = {}
        for obs in X:
            for attr, value in obs.items():
                attr_values.setdefault(attr, []).append(float(value))

        profile: dict[str, dict[str, float]] = {}
        for attr, values in attr_values.items():
            arr = np.array(values, dtype=float)
            profile[attr] = {
                "mean": float(np.mean(arr)),
                "stdev": float(np.std(arr)),
            }

        self._profile = profile
        logger.info(
            "StatisticalDetector fitted on %d samples, %d attributes",
            len(X),
            len(profile),
        )

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    def score(self, x: dict[str, float]) -> tuple[float, bool, dict[str, Any]]:
        """
        Score a single observation using z-score analysis.

        Returns
        -------
        tuple[float, bool, dict]
            - anomaly_score in [0, 1]
            - is_anomaly flag
            - details dict with per-attribute z-scores and threshold
        """
        if not self._profile:
            # Untrained: return neutral score
            logger.debug("StatisticalDetector not trained; returning neutral score")
            return 0.0, False, {"warning": "detector not trained"}

        z_scores: dict[str, float] = {}
        for attr, value in x.items():
            if attr not in self._profile:
                z_scores[attr] = 0.0
                continue

            stats = self._profile[attr]
            stdev = stats["stdev"]
            if stdev == 0.0:
                z_scores[attr] = 0.0
            else:
                z_scores[attr] = float((float(value) - stats["mean"]) / stdev)

        if not z_scores:
            return 0.0, False, {"z_scores": {}, "threshold": self.threshold}

        abs_z_scores = {attr: abs(z) for attr, z in z_scores.items()}
        max_abs_z = max(abs_z_scores.values()) if abs_z_scores else 0.0

        # Normalise to [0, 1]: saturate at threshold
        anomaly_score = float(min(max_abs_z / self.threshold, 1.0))
        is_anomaly = any(abs_z > self.threshold for abs_z in abs_z_scores.values())

        details: dict[str, Any] = {
            "z_scores": z_scores,
            "abs_z_scores": abs_z_scores,
            "max_abs_z": max_abs_z,
            "threshold": self.threshold,
            "anomalous_attributes": [
                attr for attr, abs_z in abs_z_scores.items()
                if abs_z > self.threshold
            ],
        }
        return anomaly_score, is_anomaly, details

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def is_trained(self) -> bool:
        return bool(self._profile)
