"""
Isolation Forest anomaly detector.

Wraps sklearn's IsolationForest to work with named-attribute dicts and
provides a simple permutation-based per-feature importance approximation.
"""

from __future__ import annotations

import logging
import random
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest

from app.detectors.base import AnomalyDetector

logger = logging.getLogger(__name__)


class IsolationForestDetector(AnomalyDetector):
    """
    Anomaly detector based on sklearn IsolationForest.

    The decision_function output (higher = more normal) is inverted and
    normalised to [0, 1] so that higher score = more anomalous.
    """

    name: str = "isolation_forest"

    def __init__(
        self,
        contamination: float = 0.1,
        random_state: int = 42,
        threshold: float = 0.6,
    ) -> None:
        """
        Parameters
        ----------
        contamination:
            Expected proportion of outliers in the training data.
        random_state:
            Random seed for reproducibility.
        threshold:
            Anomaly score above which an observation is considered anomalous.
        """
        self.contamination = contamination
        self.random_state = random_state
        self.threshold = threshold

        self._clf: IsolationForest | None = None
        self._feature_names: list[str] = []

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def fit(self, X: list[dict[str, float]]) -> None:
        """
        Fit the Isolation Forest on a list of attribute dicts.

        Feature order is determined by the sorted key set of the first sample
        and kept consistent for scoring.

        Parameters
        ----------
        X:
            List of {attr_name: float} dicts.
        """
        if not X:
            logger.warning("IsolationForestDetector.fit called with empty dataset")
            return

        # Derive stable feature order from the union of all observed keys
        all_keys: set[str] = set()
        for obs in X:
            all_keys.update(obs.keys())
        self._feature_names = sorted(all_keys)

        # Build matrix (missing values default to 0)
        matrix = np.array(
            [
                [obs.get(feat, 0.0) for feat in self._feature_names]
                for obs in X
            ],
            dtype=float,
        )

        self._clf = IsolationForest(
            contamination=self.contamination,
            random_state=self.random_state,
            n_estimators=100,
        )
        self._clf.fit(matrix)
        logger.info(
            "IsolationForestDetector fitted on %d samples, %d features",
            len(X),
            len(self._feature_names),
        )

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    def _to_vector(self, x: dict[str, float]) -> np.ndarray:
        """Convert attribute dict to aligned feature vector."""
        return np.array(
            [x.get(feat, 0.0) for feat in self._feature_names],
            dtype=float,
        ).reshape(1, -1)

    def _decision_to_score(self, decision_value: float) -> float:
        """
        Convert IsolationForest decision_function output to an anomaly score.

        decision_function returns values around 0.0; more negative = more anomalous.
        We map it to [0, 1] so that higher = more anomalous.
        """
        # Typical range for decision_function is roughly [-0.5, 0.5]
        # Clamp and rescale: anomaly_score = clip((−d + 0.5) / 1.0, 0, 1)
        return float(np.clip((-decision_value + 0.5), 0.0, 1.0))

    def score(self, x: dict[str, float]) -> tuple[float, bool, dict[str, Any]]:
        """
        Score a single observation.

        Returns
        -------
        tuple[float, bool, dict]
            - anomaly_score in [0, 1] (higher = more anomalous)
            - is_anomaly flag
            - details with decision value and feature contributions
        """
        if self._clf is None or not self._feature_names:
            logger.debug("IsolationForestDetector not trained; returning neutral score")
            return 0.0, False, {"warning": "detector not trained"}

        vec = self._to_vector(x)
        decision = float(self._clf.decision_function(vec)[0])
        anomaly_score = self._decision_to_score(decision)
        is_anomaly = anomaly_score > self.threshold

        details: dict[str, Any] = {
            "decision_value": decision,
            "threshold": self.threshold,
            "n_features": len(self._feature_names),
        }
        return anomaly_score, is_anomaly, details

    # ------------------------------------------------------------------
    # Per-feature importance (permutation approximation)
    # ------------------------------------------------------------------

    def shap_values(self, x: dict[str, float]) -> dict[str, float]:
        """
        Approximate per-feature contribution using permutation importance.

        For each feature: shuffle its value (replace with mean from training),
        measure the change in anomaly score, and normalise contributions.

        Parameters
        ----------
        x:
            The observation to explain.

        Returns
        -------
        dict[str, float]
            Maps feature name to its fractional contribution in [0, 1].
        """
        if self._clf is None or not self._feature_names:
            return {}

        base_score, _, _ = self.score(x)
        importances: dict[str, float] = {}

        for feat in self._feature_names:
            # Perturb: replace feature with 0 (neutral / missing)
            perturbed = dict(x)
            original_val = perturbed.pop(feat, 0.0)
            perturbed[feat] = 0.0
            perturbed_score, _, _ = self.score(perturbed)
            importances[feat] = abs(perturbed_score - base_score)
            # Restore (not strictly needed since we copied, but explicit)
            perturbed[feat] = original_val

        total = sum(importances.values())
        if total == 0.0:
            return {feat: 0.0 for feat in self._feature_names}

        return {feat: v / total for feat, v in importances.items()}

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def is_trained(self) -> bool:
        return self._clf is not None and bool(self._feature_names)
