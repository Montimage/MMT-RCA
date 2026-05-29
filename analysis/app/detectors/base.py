"""
Abstract base class for anomaly detectors.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class AnomalyDetector(ABC):
    """
    Interface for all anomaly detectors used in MMT-RCA.

    Subclasses must implement fit(), score(), and is_trained().
    """

    #: Human-readable name used in result payloads and logs.
    name: str = "base_detector"

    @abstractmethod
    def fit(self, X: list[dict[str, float]]) -> None:
        """
        Train the detector on a list of normalised attribute dicts.

        Parameters
        ----------
        X:
            Training samples; each is a {attr_name: value} mapping.
        """

    @abstractmethod
    def score(
        self, x: dict[str, float]
    ) -> tuple[float, bool, dict]:
        """
        Score a single observation.

        Parameters
        ----------
        x:
            A {attr_name: value} mapping of the current observation.

        Returns
        -------
        tuple[float, bool, dict]
            - anomaly_score: float in [0, 1], higher = more anomalous
            - is_anomaly:    True if the detector considers this anomalous
            - details:       Detector-specific diagnostics (e.g. z-scores)
        """

    @abstractmethod
    def is_trained(self) -> bool:
        """Return True if the detector has been trained and is ready to score."""
