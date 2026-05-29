"""
Prompt builder for the RCA synthesis LLM call.

Constructs a focused, data-grounded prompt that instructs the model to
produce a structured JSON response without hallucinating.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are an expert in network and system security incident analysis working \
within the MMT-RCA (Montimage Root Cause Analysis) platform.

Your task is to perform root cause analysis strictly based on the evidence \
provided. Do NOT hallucinate, infer, or assume information that is not \
explicitly present in the data given to you.

Always respond with valid JSON in the exact format requested. Keep your \
answers concise and evidence-based.\
"""


class PromptBuilder:
    """Builds structured prompts for RCA synthesis."""

    def build_rca_prompt(self, context: dict[str, Any]) -> tuple[str, str]:
        """
        Build the (system_prompt, user_prompt) pair for RCA synthesis.

        Parameters
        ----------
        context:
            Dictionary containing all evidence fields:
            - timestamp (str)
            - source_id (str)
            - project_description (str | None)
            - raw_attributes (dict[str, float])
            - anomaly_score (float)
            - is_anomaly (bool)
            - event_type (str)
            - anomaly_details (list[dict])  – one per detector
            - shap_values (dict[str, float])
            - best_match (dict | None)
            - top_k_matches (list[dict])

        Returns
        -------
        tuple[str, str]
            (system_prompt, user_prompt)
        """
        # --- gather evidence ---
        timestamp = context.get("timestamp", "unknown")
        source_id = context.get("source_id", "unknown")
        project_desc = context.get("project_description") or "No project description available."
        raw_attrs = context.get("raw_attributes") or {}
        anomaly_score = context.get("anomaly_score", 0.0)
        is_anomaly = context.get("is_anomaly", False)
        event_type = context.get("event_type", "UNKNOWN")
        anomaly_details = context.get("anomaly_details") or []
        shap_values = context.get("shap_values") or {}
        best_match = context.get("best_match")
        top_k_matches = context.get("top_k_matches") or []

        # --- top contributing attributes ---
        sorted_shap = sorted(shap_values.items(), key=lambda kv: kv[1], reverse=True)[:5]

        # --- z-score details from statistical detector ---
        z_scores: dict[str, float] = {}
        for det in anomaly_details:
            if det.get("detector") == "statistical_zscore":
                z_scores = det.get("details", {}).get("z_scores", {})
                break
        anomalous_attrs = [
            attr for attr, z in z_scores.items() if abs(z) > 3.0
        ]

        # --- build user prompt sections ---
        lines: list[str] = []

        lines.append("## System Description")
        lines.append(project_desc)
        lines.append("")

        lines.append("## Observation Context")
        lines.append(f"- Timestamp: {timestamp}")
        lines.append(f"- Source: {source_id}")
        lines.append(f"- Overall anomaly score: {anomaly_score:.3f} (is_anomaly={is_anomaly})")
        lines.append(f"- Classification: {event_type}")
        lines.append("")

        if raw_attrs:
            lines.append("## Raw Attribute Values")
            for attr, val in list(raw_attrs.items())[:20]:  # cap to avoid token overflow
                z = z_scores.get(attr)
                z_str = f"  [z={z:.2f}]" if z is not None else ""
                lines.append(f"  {attr}: {val:.4f}{z_str}")
            if len(raw_attrs) > 20:
                lines.append(f"  ... and {len(raw_attrs) - 20} more attributes")
            lines.append("")

        if anomalous_attrs:
            lines.append("## Anomalous Attributes (|z| > 3.0)")
            for attr in anomalous_attrs[:10]:
                lines.append(f"  - {attr}: z={z_scores[attr]:.2f}")
            lines.append("")

        if sorted_shap:
            lines.append("## Top Contributing Attributes (SHAP Approximation)")
            for attr, contrib in sorted_shap:
                lines.append(f"  - {attr}: {contrib:.3f} ({contrib * 100:.1f}%)")
            lines.append("")

        if best_match:
            lines.append("## Best Knowledge-Base Match")
            lines.append(f"  - Label: {best_match.get('label', 'N/A')}")
            lines.append(f"  - Similarity score: {best_match.get('score', 0):.3f}")
            desc = best_match.get("description")
            if desc:
                lines.append(f"  - Description: {desc}")
            lines.append("")

        if top_k_matches:
            lines.append("## Top-K Knowledge-Base Matches")
            for i, match in enumerate(top_k_matches[:3], start=1):
                lines.append(
                    f"  {i}. {match.get('label', 'N/A')} "
                    f"(score={match.get('score', 0):.3f})"
                )
            lines.append("")

        lines.append("## Detector Results")
        for det in anomaly_details:
            lines.append(
                f"  - {det.get('detector', 'unknown')}: "
                f"score={det.get('score', 0):.3f}, "
                f"is_anomaly={det.get('is_anomaly', False)}"
            )
        lines.append("")

        lines.append("## Instructions")
        lines.append(
            "Based ONLY on the data provided above, perform root cause analysis. "
            "Do not add information that is not present in the data."
        )
        lines.append("")
        lines.append("Respond with ONLY valid JSON in this exact format:")
        lines.append(json.dumps(
            {
                "root_cause": "One concise sentence describing the root cause",
                "confidence": "HIGH|MEDIUM|LOW",
                "evidence": [
                    "Evidence bullet 1 citing specific data",
                    "Evidence bullet 2 citing specific data",
                    "Evidence bullet 3 (optional)",
                ],
                "actions": [
                    "Specific action 1",
                    "Specific action 2",
                    "Specific action 3 (optional)",
                ],
            },
            indent=2,
        ))
        lines.append("")
        lines.append(
            "Rules: "
            "(1) root_cause must be a single sentence. "
            "(2) confidence must be HIGH if anomaly_score > 0.8 and a KB match > 0.75 exists, "
            "MEDIUM if anomaly but uncertain match, LOW otherwise. "
            "(3) evidence items must reference specific attribute names or scores from the data above. "
            "(4) actions must be concrete and actionable. "
            "(5) Return ONLY the JSON object, no markdown fences, no explanations."
        )

        user_prompt = "\n".join(lines)
        return _SYSTEM_PROMPT, user_prompt
