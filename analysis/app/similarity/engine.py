"""
Similarity engine for knowledge-base matching.

Generalises the rca.py similarity algorithm and supports multiple metrics.
The adjusted_cosine metric is an exact port of the algorithm from rca.py.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
from scipy import spatial

logger = logging.getLogger(__name__)


class SimilarityEngine:
    """
    Compute similarity scores between feature vectors and knowledge-base entries.

    Supported metrics: adjusted_cosine (default), cosine, euclidean, manhattan.
    """

    # ------------------------------------------------------------------
    # Metric implementations
    # ------------------------------------------------------------------

    def adjusted_cosine(self, a1: np.ndarray, a2: np.ndarray) -> float:
        """
        Adjusted cosine similarity ported exactly from rca.py.

        mean_a1a2 = sum(a1 + a2) / (len(a1) + len(a2))
        score = abs(1 - cosine_distance(a1 - mean_a1a2, a2 - mean_a1a2))
        """
        if len(a1) == 0 or len(a2) == 0:
            return 0.0

        mean_a1a2 = float(np.sum(a1 + a2)) / (len(a1) + len(a2))
        shifted_a1 = a1 - mean_a1a2
        shifted_a2 = a2 - mean_a1a2

        # Guard against zero vectors after shifting
        if np.allclose(shifted_a1, 0) or np.allclose(shifted_a2, 0):
            return 0.0

        try:
            dist = spatial.distance.cosine(shifted_a1, shifted_a2)
            score = abs(1.0 - dist)
        except Exception as exc:
            logger.debug("adjusted_cosine computation error: %s", exc)
            score = 0.0

        return float(np.clip(score, 0.0, 1.0))

    def cosine(self, a1: np.ndarray, a2: np.ndarray) -> float:
        """Standard cosine similarity in [0, 1]."""
        if len(a1) == 0 or len(a2) == 0:
            return 0.0
        if np.allclose(a1, 0) or np.allclose(a2, 0):
            return 0.0
        try:
            return float(np.clip(1.0 - spatial.distance.cosine(a1, a2), 0.0, 1.0))
        except Exception as exc:
            logger.debug("cosine computation error: %s", exc)
            return 0.0

    def euclidean(self, a1: np.ndarray, a2: np.ndarray) -> float:
        """
        Euclidean similarity mapped to [0, 1] via 1 / (1 + distance).
        """
        if len(a1) == 0 or len(a2) == 0:
            return 0.0
        dist = float(np.linalg.norm(a1 - a2))
        return 1.0 / (1.0 + dist)

    def manhattan(self, a1: np.ndarray, a2: np.ndarray) -> float:
        """
        Manhattan (city-block) similarity mapped to [0, 1] via 1 / (1 + distance).
        """
        if len(a1) == 0 or len(a2) == 0:
            return 0.0
        dist = float(np.sum(np.abs(a1 - a2)))
        return 1.0 / (1.0 + dist)

    # ------------------------------------------------------------------
    # Alignment helper
    # ------------------------------------------------------------------

    def _align_vectors(
        self,
        query_vec: dict[str, float],
        kb_vec: dict[str, float],
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Produce two aligned numpy arrays from two attribute dicts.

        The union of all keys is used; missing keys default to 0.
        """
        all_keys = sorted(set(query_vec) | set(kb_vec))
        q = np.array([query_vec.get(k, 0.0) for k in all_keys], dtype=float)
        k = np.array([kb_vec.get(k, 0.0) for k in all_keys], dtype=float)
        return q, k

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def compare(
        self,
        query_vec: dict[str, float],
        kb_entry_vec: dict[str, float],
        metric: str = "adjusted_cosine",
    ) -> float:
        """
        Compute the similarity score between two feature-vector dicts.

        Parameters
        ----------
        query_vec:
            The normalised feature vector of the current observation.
        kb_entry_vec:
            The normalised feature vector of a KB entry.
        metric:
            One of "adjusted_cosine", "cosine", "euclidean", "manhattan".

        Returns
        -------
        float
            Similarity score in [0, 1].
        """
        q, k = self._align_vectors(query_vec, kb_entry_vec)

        dispatch: dict[str, Any] = {
            "adjusted_cosine": self.adjusted_cosine,
            "cosine": self.cosine,
            "euclidean": self.euclidean,
            "manhattan": self.manhattan,
        }
        fn = dispatch.get(metric)
        if fn is None:
            logger.warning("Unknown metric '%s', falling back to adjusted_cosine", metric)
            fn = self.adjusted_cosine

        return fn(q, k)

    def top_k(
        self,
        query_vec: dict[str, float],
        kb_entries: list[dict[str, Any]],
        k: int = 5,
        metric: str = "adjusted_cosine",
    ) -> list[dict[str, Any]]:
        """
        Return the top-k KB entries sorted by descending similarity.

        Parameters
        ----------
        query_vec:
            Normalised feature vector of the current observation.
        kb_entries:
            List of KB entry dicts. Each must have keys:
            ``id``, ``label``, ``feature_vector`` (dict), and optionally
            ``description``.
        k:
            Maximum number of results to return.
        metric:
            Similarity metric to use.

        Returns
        -------
        list[dict]
            Each element: {id, label, score, description}.
        """
        results: list[dict[str, Any]] = []
        for entry in kb_entries:
            try:
                fv = entry.get("feature_vector") or {}
                score = self.compare(query_vec, fv, metric=metric)
                results.append(
                    {
                        "id": str(entry.get("id", "")),
                        "label": entry.get("label", ""),
                        "score": score,
                        "description": entry.get("description"),
                    }
                )
            except Exception as exc:
                logger.warning("Error scoring KB entry %s: %s", entry.get("id"), exc)

        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:k]

    def shap_attribution(
        self,
        query_vec: dict[str, float],
        kb_vec: dict[str, float],
    ) -> dict[str, float]:
        """
        Approximate per-attribute contribution to the similarity score.

        Each attribute contribution is:
            abs(q_i * k_i) / sum(abs(q_j * k_j))

        Returns
        -------
        dict[str, float]
            Maps attribute name to its fractional contribution in [0, 1].
            Returns empty dict if denominator is zero.
        """
        all_keys = sorted(set(query_vec) | set(kb_vec))
        contributions: dict[str, float] = {}

        products = [
            abs(query_vec.get(k, 0.0) * kb_vec.get(k, 0.0))
            for k in all_keys
        ]
        total = sum(products)

        if total == 0.0:
            return {}

        for key, prod in zip(all_keys, products):
            contributions[key] = prod / total

        return contributions
