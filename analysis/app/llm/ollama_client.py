"""
Async HTTP client for the Ollama LLM service.

Handles model availability checks, text generation, and graceful degradation
when Ollama is not reachable.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_GENERATE_TIMEOUT = 60.0  # seconds
_CONNECT_TIMEOUT = 5.0    # seconds for availability check

# Global semaphore: only one LLM call at a time to avoid Ollama queue buildup
_llm_semaphore = asyncio.Semaphore(1)


class OllamaClient:
    """
    Thin async wrapper around the Ollama REST API.

    All methods degrade gracefully if Ollama is unreachable.
    """

    def __init__(self, base_url: str, model: str) -> None:
        """
        Parameters
        ----------
        base_url:
            Root URL of the Ollama service, e.g. "http://ollama:11434".
        model:
            Model tag to use, e.g. "llama3.1".
        """
        self.base_url = base_url.rstrip("/")
        self.model = model

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    async def generate(
        self,
        prompt: str,
        system: str | None = None,
    ) -> str:
        """
        Generate a completion via POST /api/generate (non-streaming).

        Parameters
        ----------
        prompt:
            User prompt text.
        system:
            Optional system prompt.

        Returns
        -------
        str
            Generated text, or a fallback message on error.
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_predict": 512,
            },
        }
        if system:
            payload["system"] = system

        # One LLM call at a time — queue; skip if too many are queued
        if _llm_semaphore.locked():
            logger.debug("LLM already busy — skipping this request to avoid queue buildup")
            return "LLM synthesis unavailable - queue busy"
        async with _llm_semaphore:
            return await self._do_generate(payload)

    async def _do_generate(self, payload: dict) -> str:
        try:
            async with httpx.AsyncClient(timeout=_GENERATE_TIMEOUT) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                return str(data.get("response", ""))
        except httpx.TimeoutException:
            logger.warning("Ollama generate timed out after %.0fs", _GENERATE_TIMEOUT)
            return "LLM synthesis unavailable - request timed out"
        except (httpx.ConnectError, httpx.ConnectTimeout):
            logger.warning("Ollama is not reachable at %s", self.base_url)
            return "LLM synthesis unavailable - Ollama not reachable"
        except Exception as exc:
            logger.error("Ollama generate error: %s", exc)
            return f"LLM synthesis unavailable - unexpected error: {exc}"

    async def chat(self, messages: list[dict[str, str]]) -> str:
        """
        Generate a chat completion via POST /api/chat (non-streaming).

        Parameters
        ----------
        messages:
            List of {"role": "...", "content": "..."} dicts.

        Returns
        -------
        str
            Generated assistant message, or a fallback message on error.
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_predict": 512,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=_GENERATE_TIMEOUT) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                return str(data.get("message", {}).get("content", ""))
        except httpx.TimeoutException:
            logger.warning("Ollama chat timed out after %.0fs", _GENERATE_TIMEOUT)
            return "LLM synthesis unavailable - request timed out"
        except (httpx.ConnectError, httpx.ConnectTimeout):
            logger.warning("Ollama is not reachable at %s", self.base_url)
            return "LLM synthesis unavailable - Ollama not reachable"
        except Exception as exc:
            logger.error("Ollama chat error: %s", exc)
            return f"LLM synthesis unavailable - unexpected error: {exc}"

    # ------------------------------------------------------------------
    # Availability & management
    # ------------------------------------------------------------------

    async def is_available(self) -> bool:
        """
        Check whether Ollama is running and the configured model is loaded.

        Returns
        -------
        bool
            True if reachable and the model tag is present.
        """
        try:
            async with httpx.AsyncClient(timeout=_CONNECT_TIMEOUT) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                data = response.json()
                models = data.get("models", [])
                # Model names may include tags like "llama3.1:latest"
                for m in models:
                    name = m.get("name", "")
                    if name == self.model or name.startswith(self.model + ":"):
                        return True
                logger.info(
                    "Ollama reachable but model '%s' not found in %s",
                    self.model,
                    [m.get("name") for m in models],
                )
                return False
        except Exception as exc:
            logger.debug("Ollama availability check failed: %s", exc)
            return False

    async def pull_model(self) -> bool:
        """
        Pull the configured model from the Ollama registry.

        Returns
        -------
        bool
            True if the pull succeeded.
        """
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/pull",
                    json={"name": self.model, "stream": False},
                )
                response.raise_for_status()
                logger.info("Ollama model '%s' pulled successfully", self.model)
                return True
        except Exception as exc:
            logger.error("Failed to pull Ollama model '%s': %s", self.model, exc)
            return False
