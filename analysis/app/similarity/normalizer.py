"""
Normalisation profile for feature vectors.

Ported and refactored from the original MMT-RCA ll1_learning_standard.py algorithm.

The original algorithm:
  1. Collects raw values for each attribute across all observations.
  2. Computes mean, stdev, max, min per attribute → stored as a "norm_profile".
  3. Normalises a value using:
       if a >= max  → return 1
       if a <= min  → return 0
       else         → standardise then rescale to [0, 1]
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


class NormProfile:
    """
    Per-attribute statistical profile used to normalise observations.

    Each entry in *per_attribute* has the shape::

        {
            "mean":  float,
            "stdev": float,
            "max":   float,
            "min":   float,
        }
    """

    def __init__(self, per_attribute: dict[str, dict[str, float]]) -> None:
        self.per_attribute: dict[str, dict[str, float]] = per_attribute

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_observations(cls, observations: list[dict[str, float]]) -> "NormProfile":
        """
        Build a NormProfile from a list of attribute dicts.

        Parameters
        ----------
        observations:
            Each element is a mapping {attr_name: numeric_value}.

        Returns
        -------
        NormProfile
            Populated with per-attribute statistics.
        """
        if not observations:
            logger.warning("NormProfile.from_observations called with empty list")
            return cls({})

        # Collect values per attribute
        attr_values: dict[str, list[float]] = {}
        for obs in observations:
            for attr, value in obs.items():
                attr_values.setdefault(attr, []).append(float(value))

        per_attribute: dict[str, dict[str, float]] = {}
        for attr, values in attr_values.items():
            arr = np.array(values, dtype=float)
            per_attribute[attr] = {
                "mean": float(np.mean(arr)),
                "stdev": float(np.std(arr)),
                "max": float(np.max(arr)),
                "min": float(np.min(arr)),
            }

        logger.debug(
            "NormProfile built from %d observations, %d attributes",
            len(observations),
            len(per_attribute),
        )
        return cls(per_attribute)

    # ------------------------------------------------------------------
    # Normalisation
    # ------------------------------------------------------------------

    def _normalize_value(
        self,
        a: float,
        mean: float,
        stdev: float,
        a_max: float,
        a_min: float,
    ) -> float:
        """
        Normalise a single value to [0, 1].

        Exact port of the original algorithm from ll1_learning_standard.py:
          - a >= a_max  → 1
          - a <= a_min  → 0
          - otherwise   → (z - z_min) / (z_max - z_min)  where z = (a - mean) / stdev
        """
        if a >= a_max:
            return 1.0
        if a <= a_min:
            return 0.0

        # Guard: constant attribute (stdev == 0) → all values are the same
        if stdev == 0.0:
            return 0.0

        a_std = (a - mean) / stdev
        a_max_std = (a_max - mean) / stdev
        a_min_std = (a_min - mean) / stdev

        denom = a_max_std - a_min_std
        if denom == 0.0:
            return 0.0

        return float((a_std - a_min_std) / denom)

    def normalize(self, attributes: dict[str, float]) -> dict[str, float]:
        """
        Normalise a single observation dict using the stored statistics.

        Attributes not present in the profile are mapped to 0.
        Attributes not present in *attributes* are skipped.

        Parameters
        ----------
        attributes:
            Raw {attr_name: value} dict.

        Returns
        -------
        dict[str, float]
            Normalised values in [0, 1] for each input attribute.
        """
        normalized: dict[str, float] = {}
        for attr, value in attributes.items():
            if attr not in self.per_attribute:
                # Unknown attribute – treat as neutral (0)
                normalized[attr] = 0.0
                continue

            stats = self.per_attribute[attr]
            normalized[attr] = self._normalize_value(
                float(value),
                stats["mean"],
                stats["stdev"],
                stats["max"],
                stats["min"],
            )
        return normalized

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a plain dict suitable for JSONB storage."""
        return {"per_attribute": self.per_attribute}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "NormProfile":
        """Deserialise from DB storage format."""
        return cls(per_attribute=d.get("per_attribute", {}))

    def __repr__(self) -> str:  # pragma: no cover
        return f"NormProfile(attributes={list(self.per_attribute.keys())})"
