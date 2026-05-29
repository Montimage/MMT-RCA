"""
LLM-based RCA synthesizer.

Orchestrates prompt construction, Ollama API call, and structured
JSON response parsing.  Degrades gracefully when Ollama is not available
or when the model produces malformed output.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.llm.ollama_client import OllamaClient
from app.llm.prompt_builder import PromptBuilder

logger = logging.getLogger(__name__)

_FALLBACK_RESULT: dict[str, Any] = {
    "root_cause": "Analysis unavailable",
    "confidence": "LOW",
    "evidence": [],
    "actions": [],
}

_OLLAMA_UNAVAILABLE_RESULT: dict[str, Any] = {
    "root_cause": "LLM synthesis unavailable - Ollama not reachable",
    "confidence": "LOW",
    "evidence": [],
    "actions": [],
}


def _extract_json(text: str) -> dict[str, Any] | None:
    """
    Try to extract a JSON object from an LLM response string.

    Handles:
    - Clean JSON
    - JSON embedded in markdown code fences (```json ... ```)
    - JSON anywhere in a longer string
    """
    # 1. Direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # 2. Strip markdown fences
    fenced = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
    if fenced:
        try:
            return json.loads(fenced.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 3. Find first { ... } block
    brace_match = re.search(r"\{[\s\S]+\}", text)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            pass

    return None


class LLMSynthesizer:
    """
    Synthesizes an RCA narrative from structured evidence using an LLM.
    """

    def __init__(self, client: OllamaClient, prompt_builder: PromptBuilder) -> None:
        self._client = client
        self._prompt_builder = prompt_builder

    async def synthesize(self, evidence: dict[str, Any]) -> dict[str, Any]:
        """
        Produce a structured RCA result from the provided evidence.

        Parameters
        ----------
        evidence:
            Must contain:
            - anomaly_score (float)
            - anomaly_details (list[dict])  – one dict per detector
            - shap_values (dict[str, float])
            - best_match (dict | None)
            - top_k_matches (list[dict])
            - project_description (str | None)
            - timestamp (str | datetime)
            - source_id (str)
            - raw_attributes (dict[str, float])

        Returns
        -------
        dict
            Keys: root_cause (str), confidence (str), evidence (list[str]),
                  actions (list[str]).
        """
        # Guard: check Ollama availability first (fast path)
        try:
            available = await self._client.is_available()
        except Exception:
            available = False

        if not available:
            logger.warning("Ollama not available; returning fallback RCA result")
            return dict(_OLLAMA_UNAVAILABLE_RESULT)

        # Build prompt
        try:
            system_prompt, user_prompt = self._prompt_builder.build_rca_prompt(evidence)
        except Exception as exc:
            logger.error("Prompt building failed: %s", exc)
            return dict(_FALLBACK_RESULT)

        # Call Ollama
        try:
            raw_response = await self._client.generate(
                prompt=user_prompt,
                system=system_prompt,
            )
        except Exception as exc:
            logger.error("Ollama generate call failed: %s", exc)
            return dict(_FALLBACK_RESULT)

        # Guard: check for built-in fallback messages from the client
        if raw_response.startswith("LLM synthesis unavailable"):
            logger.warning("Received LLM unavailability message: %s", raw_response)
            return {"root_cause": raw_response, "confidence": "LOW", "evidence": [], "actions": []}

        # Parse JSON response
        parsed = _extract_json(raw_response)
        if parsed is None:
            logger.warning(
                "Could not parse JSON from LLM response (len=%d); using fallback",
                len(raw_response),
            )
            logger.debug("Raw LLM response: %s", raw_response[:500])
            return dict(_FALLBACK_RESULT)

        # Validate and normalise the parsed response
        result: dict[str, Any] = {
            "root_cause": str(parsed.get("root_cause", _FALLBACK_RESULT["root_cause"])),
            "confidence": str(parsed.get("confidence", "LOW")).upper(),
            "evidence": list(parsed.get("evidence", [])),
            "actions": list(parsed.get("actions", [])),
        }

        # Ensure confidence is a valid value
        if result["confidence"] not in {"HIGH", "MEDIUM", "LOW"}:
            result["confidence"] = "LOW"

        logger.info(
            "LLM RCA synthesized: confidence=%s root_cause='%s...'",
            result["confidence"],
            result["root_cause"][:80],
        )
        return result
