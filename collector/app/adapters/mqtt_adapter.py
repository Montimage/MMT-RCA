import asyncio
import json
import logging
import threading
from typing import Callable

import paho.mqtt.client as mqtt

from app.adapters.base import BaseAdapter
from app.feature_map.extractor import FeatureExtractor

logger = logging.getLogger(__name__)


class MQTTAdapter(BaseAdapter):
    """
    Adapter that subscribes to one or more MQTT topics and forwards
    extracted observations to the on_observation callback.

    Config keys:
        broker   (str)       – "host:port" (port defaults to 1883)
        topics   (list[str]) – MQTT topic patterns to subscribe to
        username (str)       – optional
        password (str)       – optional
        client_id (str)      – optional; auto-generated if absent
        project_id (str)     – forwarded to on_observation
    """

    def __init__(
        self,
        config: dict,
        extractor: FeatureExtractor,
        on_observation: Callable,
        project_id: str = "",
    ) -> None:
        super().__init__(config, extractor, on_observation)
        self._project_id = project_id
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._client: mqtt.Client | None = None
        self._connected = threading.Event()

    # ------------------------------------------------------------------
    # BaseAdapter interface
    # ------------------------------------------------------------------

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()

        broker_str: str = self.config.get("broker", "localhost:1883")
        host, _, port_str = broker_str.partition(":")
        port = int(port_str) if port_str else 1883

        client_id: str = self.config.get("client_id", "") or ""
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            client_id=client_id,
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )

        # Optional authentication.
        username = self.config.get("username")
        password = self.config.get("password")
        if username:
            self._client.username_pw_set(username, password)

        # Register callbacks.
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        # Automatic reconnection: min 1 s, max 60 s back-off.
        self._client.reconnect_delay_set(min_delay=1, max_delay=60)

        logger.info("Connecting to MQTT broker %s:%s …", host, port)
        try:
            self._client.connect(host, port, keepalive=60)
        except Exception as exc:  # pylint: disable=broad-except
            logger.error("Initial MQTT connect failed: %s – will retry.", exc)

        # Run the paho network loop in a background thread so it does not
        # block the asyncio event loop.
        self._client.loop_start()

        # Block (asynchronously) until a stop is requested.
        await self._stop_event.wait()

    async def stop(self) -> None:
        logger.info("Stopping MQTT adapter for broker %s …", self.config.get("broker"))
        if self._client is not None:
            self._client.loop_stop()
            self._client.disconnect()
        if self._stop_event is not None:
            self._stop_event.set()

    # ------------------------------------------------------------------
    # Paho callbacks (called from the paho thread)
    # ------------------------------------------------------------------

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata,
        flags: dict,
        rc: int,
    ) -> None:
        if rc != 0:
            logger.error(
                "MQTT connection refused (rc=%s) – paho will retry automatically.", rc
            )
            return

        logger.info(
            "Connected to MQTT broker %s (rc=0).", self.config.get("broker")
        )
        self._connected.set()

        topics: list[str] = self.config.get("topics", [])
        for topic in topics:
            result, mid = client.subscribe(topic)
            if result == mqtt.MQTT_ERR_SUCCESS:
                logger.info("Subscribed to topic %r (mid=%s).", topic, mid)
            else:
                logger.warning(
                    "Failed to subscribe to topic %r (result=%s).", topic, result
                )

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata,
        rc: int,
    ) -> None:
        if rc != 0:
            logger.warning(
                "Unexpected MQTT disconnect (rc=%s) – paho will reconnect.", rc
            )
        else:
            logger.info("MQTT disconnected cleanly.")
        self._connected.clear()

    def _on_message(
        self,
        client: mqtt.Client,
        userdata,
        msg: mqtt.MQTTMessage,
    ) -> None:
        topic = msg.topic
        try:
            payload_str = msg.payload.decode("utf-8", errors="replace")
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("Could not decode MQTT payload on %r: %s", topic, exc)
            return

        try:
            payload = json.loads(payload_str)
        except json.JSONDecodeError as exc:
            logger.warning(
                "Invalid JSON on topic %r (%.120s…): %s", topic, payload_str, exc
            )
            return

        if not isinstance(payload, dict):
            logger.debug("Non-dict JSON payload on topic %r; skipping.", topic)
            return

        observations = self.extractor.extract(payload)
        if not observations:
            logger.debug("No observations extracted from topic %r.", topic)
            return

        for source_id, attributes in observations:
            if self._loop is None or self._loop.is_closed():
                logger.warning("Event loop unavailable; dropping observation.")
                continue
            future = asyncio.run_coroutine_threadsafe(
                self.on_observation(source_id, attributes, self._project_id),
                self._loop,
            )
            # Fire-and-forget: log any unexpected exception from the coroutine.
            future.add_done_callback(self._observation_callback)

    @staticmethod
    def _observation_callback(future) -> None:
        exc = future.exception()
        if exc is not None:
            logger.error("on_observation raised an unexpected error: %s", exc)
