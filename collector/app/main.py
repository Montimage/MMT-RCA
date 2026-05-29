"""
MMT-RCA Collector — main entry point.

Loads configuration, wires up adapters, and dispatches observations
to the analysis service over HTTP.
"""

import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone
from typing import Any

import httpx
import yaml

from app.config import Settings
from app.adapters.base import BaseAdapter
from app.adapters.mqtt_adapter import MQTTAdapter
from app.feature_map.extractor import FeatureExtractor


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
    )


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Observation callback
# ---------------------------------------------------------------------------

def make_on_observation(
    http_client: httpx.AsyncClient,
    analysis_url: str,
):
    """
    Factory that returns an async coroutine suitable for passing to adapters.

    The returned coroutine:
    - POSTs the observation to ``{analysis_url}/analyze``
    - Logs the RCA result returned by the analysis service
    - Handles HTTP and network errors without raising (collector keeps running)
    """

    async def on_observation(
        source_id: str,
        attributes: dict[str, float],
        project_id: str,
    ) -> None:
        timestamp = datetime.now(tz=timezone.utc).isoformat()
        payload = {
            "project_id": project_id,
            "observation": {
                "timestamp": timestamp,
                "source_id": source_id,
                "attributes": attributes,
            },
        }

        try:
            response = await http_client.post(
                f"{analysis_url}/analyze",
                json=payload,
                timeout=10.0,
            )
            response.raise_for_status()
        except httpx.TimeoutException:
            logger.warning(
                "Timeout POSTing observation for source=%r project=%r.",
                source_id,
                project_id,
            )
            return
        except httpx.HTTPStatusError as exc:
            logger.error(
                "HTTP %s from analysis service for source=%r project=%r: %s",
                exc.response.status_code,
                source_id,
                project_id,
                exc.response.text[:200],
            )
            return
        except httpx.RequestError as exc:
            logger.error(
                "Network error contacting analysis service for source=%r: %s",
                source_id,
                exc,
            )
            return
        except Exception as exc:  # pylint: disable=broad-except
            logger.error(
                "Unexpected error sending observation for source=%r: %s",
                source_id,
                exc,
                exc_info=True,
            )
            return

        # Log the RCA result from the analysis service.
        try:
            result: dict[str, Any] = response.json()
            event_type: str = result.get("event_type", "unknown")
            best_match: str | None = None

            matches = result.get("matches") or []
            if matches and isinstance(matches, list):
                top = matches[0]
                if isinstance(top, dict):
                    best_match = top.get("label") or top.get("name")

            narrative: str = str(result.get("narrative", ""))[:100]

            logger.info(
                "RCA result | source=%r event_type=%s best_match=%s narrative=%.100s",
                source_id,
                event_type,
                best_match,
                narrative,
            )
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning(
                "Could not parse RCA response for source=%r: %s", source_id, exc
            )

    return on_observation


# ---------------------------------------------------------------------------
# Adapter factory
# ---------------------------------------------------------------------------

_ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {
    "mqtt": MQTTAdapter,
}


def _build_adapter(
    input_cfg: dict,
    extractor: FeatureExtractor,
    on_observation,
    project_id: str,
) -> BaseAdapter:
    adapter_type: str = input_cfg.get("adapter", "").lower()
    cls = _ADAPTER_REGISTRY.get(adapter_type)
    if cls is None:
        raise ValueError(
            f"Unknown adapter type {adapter_type!r}. "
            f"Supported: {sorted(_ADAPTER_REGISTRY)}"
        )
    if adapter_type == "mqtt":
        return cls(
            config=input_cfg,
            extractor=extractor,
            on_observation=on_observation,
            project_id=project_id,
        )
    # Generic fallback for future adapters that don't need project_id injected
    # at construction time.
    return cls(
        config=input_cfg,
        extractor=extractor,
        on_observation=on_observation,
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def run() -> None:
    settings = Settings()
    _configure_logging(settings.LOG_LEVEL)

    logger.info("MMT-RCA Collector starting up.")
    logger.info("CONFIG_PATH=%s", settings.CONFIG_PATH)
    logger.info("ANALYSIS_URL=%s", settings.ANALYSIS_URL)

    # ------------------------------------------------------------------
    # Load YAML configuration
    # ------------------------------------------------------------------
    try:
        with open(settings.CONFIG_PATH, "r", encoding="utf-8") as fh:
            cfg: dict = yaml.safe_load(fh)
    except FileNotFoundError:
        logger.critical("Config file not found: %s", settings.CONFIG_PATH)
        sys.exit(1)
    except yaml.YAMLError as exc:
        logger.critical("Failed to parse config YAML: %s", exc)
        sys.exit(1)

    project_id: str = str(cfg.get("project", "default"))
    inputs: list[dict] = cfg.get("inputs", [])

    if not inputs:
        logger.warning("No inputs defined in config — collector will idle.")

    # ------------------------------------------------------------------
    # HTTP client (shared across all adapters)
    # ------------------------------------------------------------------
    async with httpx.AsyncClient(
        base_url=settings.ANALYSIS_URL,
        headers={"Content-Type": "application/json"},
        timeout=httpx.Timeout(10.0),
    ) as http_client:

        on_observation = make_on_observation(http_client, settings.ANALYSIS_URL)

        # ------------------------------------------------------------------
        # Build adapters
        # ------------------------------------------------------------------
        adapters: list[BaseAdapter] = []
        for idx, input_cfg in enumerate(inputs):
            try:
                feature_map: dict[str, str] = input_cfg.get("feature_map", {})
                group_by: str | None = input_cfg.get("group_by")
                extractor = FeatureExtractor(
                    feature_map=feature_map,
                    group_by=group_by,
                )
                adapter = _build_adapter(
                    input_cfg=input_cfg,
                    extractor=extractor,
                    on_observation=on_observation,
                    project_id=project_id,
                )
                adapters.append(adapter)
                logger.info(
                    "Registered adapter #%d: type=%r broker=%s topics=%s",
                    idx,
                    input_cfg.get("adapter"),
                    input_cfg.get("broker", "n/a"),
                    input_cfg.get("topics", []),
                )
            except Exception as exc:  # pylint: disable=broad-except
                logger.error(
                    "Failed to build adapter #%d (%s): %s — skipping.",
                    idx,
                    input_cfg.get("adapter", "?"),
                    exc,
                    exc_info=True,
                )

        if not adapters:
            logger.warning("No adapters could be started. Exiting.")
            return

        # ------------------------------------------------------------------
        # Graceful shutdown on SIGTERM / SIGINT
        # ------------------------------------------------------------------
        loop = asyncio.get_running_loop()
        shutdown_event = asyncio.Event()

        def _request_shutdown(sig_name: str) -> None:
            logger.info("Received %s — initiating graceful shutdown.", sig_name)
            shutdown_event.set()

        for sig, name in [(signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "SIGINT")]:
            try:
                loop.add_signal_handler(
                    sig, lambda n=name: _request_shutdown(n)
                )
            except (NotImplementedError, RuntimeError):
                # Windows / some environments don't support add_signal_handler.
                pass

        # ------------------------------------------------------------------
        # Start all adapters
        # ------------------------------------------------------------------
        logger.info("Starting %d adapter(s) …", len(adapters))

        async def _run_adapter(adapter: BaseAdapter) -> None:
            """Start one adapter; catch and log any unhandled exception."""
            try:
                await adapter.start()
            except asyncio.CancelledError:
                logger.debug("Adapter %r task was cancelled.", adapter)
            except Exception as exc:  # pylint: disable=broad-except
                logger.error(
                    "Adapter %r raised an unhandled exception: %s",
                    adapter,
                    exc,
                    exc_info=True,
                )

        adapter_tasks = [
            asyncio.create_task(_run_adapter(adapter)) for adapter in adapters
        ]

        # Wait until either a shutdown signal arrives or all adapters finish.
        shutdown_task = asyncio.create_task(shutdown_event.wait())
        done, pending = await asyncio.wait(
            [shutdown_task, *adapter_tasks],
            return_when=asyncio.FIRST_COMPLETED,
        )

        # ------------------------------------------------------------------
        # Teardown
        # ------------------------------------------------------------------
        logger.info("Shutting down adapters …")
        stop_coros = [adapter.stop() for adapter in adapters]
        results = await asyncio.gather(*stop_coros, return_exceptions=True)
        for adapter, result in zip(adapters, results):
            if isinstance(result, Exception):
                logger.warning("Error stopping adapter %r: %s", adapter, result)

        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

        logger.info("MMT-RCA Collector stopped.")


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass  # Already handled via signal handler inside run().


if __name__ == "__main__":
    main()
