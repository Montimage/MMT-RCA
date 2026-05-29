"""
MMT-RCA Sample Data Simulator

Publishes synthetic monitoring observations to an MQTT broker on a regular
interval.  A built-in FastAPI control panel (port 8001) lets you switch
between scenarios and drive learning sessions without restarting containers.

Control panel:  http://localhost:8001
API docs:       http://localhost:8001/docs
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import httpx
import numpy as np
import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.scenarios import DEFAULT_SCENARIO, SCENARIOS, Scenario

# ---------------------------------------------------------------------------
# Configuration (from env vars)
# ---------------------------------------------------------------------------
MQTT_BROKER     = os.getenv("MQTT_BROKER", "mosquitto")
MQTT_PORT       = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC_BASE = os.getenv("MQTT_TOPIC_PREFIX", "mmt-rca/simulator")
PUBLISH_INTERVAL = float(os.getenv("PUBLISH_INTERVAL", "5"))   # seconds
NUM_DEVICES      = int(os.getenv("NUM_DEVICES", "3"))
ANALYSIS_URL     = os.getenv("ANALYSIS_URL", "http://analysis:8000")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("simulator")

# ---------------------------------------------------------------------------
# Shared mutable state (guarded by a lock)
# ---------------------------------------------------------------------------
_state_lock = threading.Lock()
_current_scenario: str = os.getenv("SCENARIO", DEFAULT_SCENARIO)
_active_session_id: str | None = None
_publish_count: int = 0
_anomaly_count: int = 0

# ---------------------------------------------------------------------------
# MQTT client
# ---------------------------------------------------------------------------
_mqtt_client: mqtt.Client | None = None
_mqtt_connected = threading.Event()


def _build_mqtt_client() -> mqtt.Client:
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
        client_id=f"mmt-rca-simulator-{uuid.uuid4().hex[:8]}",
        clean_session=True,
    )

    def on_connect(c, userdata, flags, rc):
        if rc == 0:
            _mqtt_connected.set()
            logger.info("MQTT connected to %s:%s", MQTT_BROKER, MQTT_PORT)
        else:
            logger.error("MQTT connect failed rc=%s", rc)

    def on_disconnect(c, userdata, rc):
        _mqtt_connected.clear()
        if rc != 0:
            logger.warning("MQTT disconnected unexpectedly (rc=%s), reconnecting…", rc)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(1, 30)
    return client


def _connect_mqtt() -> None:
    global _mqtt_client
    _mqtt_client = _build_mqtt_client()
    try:
        _mqtt_client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    except Exception as exc:
        logger.warning("Initial MQTT connect failed: %s — will retry", exc)
    _mqtt_client.loop_start()


# ---------------------------------------------------------------------------
# Observation generation
# ---------------------------------------------------------------------------

def _sample_observation(scenario: Scenario, device_id: str) -> dict[str, Any]:
    """Draw one noisy observation from a scenario's distribution."""
    rng = np.random.default_rng()
    means  = scenario.metrics()
    stdevs = scenario.stdevs()

    attrs: dict[str, float] = {}
    for metric, mean in means.items():
        std = stdevs[metric]
        val = float(rng.normal(mean, std))
        # clamp to a sensible range
        if metric in ("cpu", "ram", "disk"):
            val = max(0.0, min(1.0, val))
        elif metric in ("nb_conn", "recv_rate", "pub_rate"):
            val = max(0.0, val)
        elif metric == "ms_delay":
            val = max(1.0, val)
        attrs[metric] = round(val, 4)

    return {
        "device_id": device_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **attrs,
    }


# ---------------------------------------------------------------------------
# Publisher loop (runs in a background thread)
# ---------------------------------------------------------------------------

def _publish_loop() -> None:
    global _publish_count, _anomaly_count

    logger.info(
        "Publisher started — %d device(s), interval=%.1fs, broker=%s:%s",
        NUM_DEVICES, PUBLISH_INTERVAL, MQTT_BROKER, MQTT_PORT,
    )

    while True:
        with _state_lock:
            scenario_name = _current_scenario

        scenario = SCENARIOS.get(scenario_name, SCENARIOS[DEFAULT_SCENARIO])

        for i in range(1, NUM_DEVICES + 1):
            device_id = f"gw-{i:02d}"
            obs = _sample_observation(scenario, device_id)
            topic = f"{MQTT_TOPIC_BASE}/{device_id}"
            payload = json.dumps(obs)

            if _mqtt_client and _mqtt_connected.is_set():
                _mqtt_client.publish(topic, payload, qos=0)
                with _state_lock:
                    _publish_count += 1
                    if scenario.event_type == "INCIDENT":
                        _anomaly_count += 1
                logger.debug("Published to %s: %s", topic, payload[:120])
            else:
                logger.debug("MQTT not connected yet, skipping publish.")

        time.sleep(PUBLISH_INTERVAL)


# ---------------------------------------------------------------------------
# Analysis service helpers
# ---------------------------------------------------------------------------

async def _post_analysis(path: str, body: dict) -> dict:
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{ANALYSIS_URL}{path}", json=body, timeout=30.0)
        r.raise_for_status()
        return r.json()


async def _get_analysis(path: str) -> dict:
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{ANALYSIS_URL}{path}", timeout=10.0)
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    _connect_mqtt()
    publisher_thread = threading.Thread(target=_publish_loop, daemon=True)
    publisher_thread.start()
    yield
    if _mqtt_client:
        _mqtt_client.loop_stop()
        _mqtt_client.disconnect()


app = FastAPI(
    title="MMT-RCA Simulator",
    description="Sample data source for the MMT-RCA platform.",
    version="0.1.0",
    lifespan=lifespan,
)


# ---- Pydantic models -------------------------------------------------------

class ScenarioSwitchRequest(BaseModel):
    scenario: str


class LearningStartRequest(BaseModel):
    project_id: str = "default"
    scenario: str | None = None   # use current if None


# ---- Routes ----------------------------------------------------------------

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def dashboard():
    """Simple HTML control panel."""
    with _state_lock:
        current = _current_scenario
        published = _publish_count
        anomalies = _anomaly_count
        session_id = _active_session_id

    scenario = SCENARIOS.get(current, SCENARIOS[DEFAULT_SCENARIO])
    scenario_options = "".join(
        f'<option value="{n}" {"selected" if n == current else ""}>{n}</option>'
        for n in SCENARIOS
    )
    session_html = (
        f'<p>🎓 Learning session active: <code>{session_id}</code></p>'
        if session_id else
        "<p>No active learning session.</p>"
    )

    return f"""<!DOCTYPE html>
<html><head>
  <title>MMT-RCA Simulator</title>
  <meta http-equiv="refresh" content="5">
  <style>
    body {{ font-family: monospace; max-width: 700px; margin: 40px auto; padding: 0 20px; }}
    .badge {{ display: inline-block; padding: 2px 10px; border-radius: 4px; color: #fff; }}
    .NORMAL   {{ background: #28a745; }}
    .INCIDENT {{ background: #dc3545; }}
    pre {{ background: #f4f4f4; padding: 12px; border-radius: 4px; overflow-x: auto; }}
    button {{ padding: 8px 18px; cursor: pointer; }}
  </style>
</head><body>
  <h1>MMT-RCA Simulator</h1>
  <p>
    Scenario: <strong class="badge {scenario.event_type}">{current}</strong>
    &nbsp;|&nbsp; Published: <strong>{published}</strong>
    &nbsp;|&nbsp; Anomaly msgs: <strong>{anomalies}</strong>
    &nbsp;|&nbsp; Devices: {NUM_DEVICES} &nbsp;|&nbsp; Interval: {PUBLISH_INTERVAL}s
  </p>
  <pre>{scenario.description}</pre>
  {session_html}

  <h3>Switch Scenario</h3>
  <form method="post" action="/scenario">
    <select name="scenario">{scenario_options}</select>
    <button type="submit">Switch</button>
  </form>

  <h3>Learning Session</h3>
  <form method="post" action="/learning/start">
    <button type="submit">▶ Start learning session (current scenario)</button>
  </form>
  <form method="post" action="/learning/stop">
    <button type="submit">■ Stop &amp; build KB entry</button>
  </form>

  <h3>Quick Links</h3>
  <ul>
    <li><a href="/docs">API docs (Swagger)</a></li>
    <li><a href="{ANALYSIS_URL}/docs" target="_blank">Analysis service API</a></li>
    <li><a href="{ANALYSIS_URL}/health" target="_blank">Analysis health</a></li>
    <li><a href="{ANALYSIS_URL}/events/default" target="_blank">Detected events</a></li>
  </ul>
</body></html>"""


@app.get("/status")
async def status():
    """Return simulator status."""
    with _state_lock:
        current = _current_scenario
        published = _publish_count
        anomalies = _anomaly_count
        session_id = _active_session_id

    scenario = SCENARIOS.get(current, SCENARIOS[DEFAULT_SCENARIO])
    return {
        "scenario": current,
        "event_type": scenario.event_type,
        "label": scenario.label,
        "published_total": published,
        "anomaly_messages": anomalies,
        "active_session_id": session_id,
        "mqtt_connected": _mqtt_connected.is_set(),
        "num_devices": NUM_DEVICES,
        "publish_interval_s": PUBLISH_INTERVAL,
        "topics": [f"{MQTT_TOPIC_BASE}/gw-{i:02d}" for i in range(1, NUM_DEVICES + 1)],
    }


@app.get("/scenarios")
async def list_scenarios():
    """List all available scenarios."""
    return [
        {
            "name": s.name,
            "label": s.label,
            "event_type": s.event_type,
            "description": s.description,
            "metrics": s.metrics(),
        }
        for s in SCENARIOS.values()
    ]


@app.post("/scenario")
async def switch_scenario(request: ScenarioSwitchRequest | None = None, scenario: str | None = None):
    """Switch the active scenario."""
    # Accept both JSON body and form data
    name = (request.scenario if request else None) or scenario
    if not name or name not in SCENARIOS:
        raise HTTPException(400, f"Unknown scenario '{name}'. Valid: {list(SCENARIOS)}")
    with _state_lock:
        global _current_scenario
        _current_scenario = name
    logger.info("Scenario switched to: %s", name)
    return {"scenario": name, "label": SCENARIOS[name].label}


@app.post("/learning/start")
async def start_learning(req: LearningStartRequest | None = None):
    """
    Create a learning session in the analysis service for the current scenario.
    """
    global _active_session_id

    project_id = (req.project_id if req else None) or "default"
    with _state_lock:
        scenario_name = (req.scenario if req else None) or _current_scenario

    scenario = SCENARIOS.get(scenario_name, SCENARIOS[DEFAULT_SCENARIO])

    try:
        result = await _post_analysis(
            "/learning/sessions",
            {
                "project_id": project_id,
                "label": scenario.label,
                "description": scenario.description,
                "event_type": scenario.event_type,
                "tags": [scenario_name, "simulator"],
            },
        )
        session_id = result.get("id") or result.get("session_id", "")
        with _state_lock:
            _active_session_id = session_id
        logger.info("Learning session started: %s (%s)", session_id, scenario.label)
        return {
            "session_id": session_id,
            "scenario": scenario_name,
            "label": scenario.label,
            "event_type": scenario.event_type,
            "message": "Reproducing scenario now. Call /learning/stop when ready.",
        }
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Analysis service error: {exc}") from exc


@app.post("/learning/stop")
async def stop_learning():
    """Stop the active learning session and trigger KB entry creation."""
    global _active_session_id

    with _state_lock:
        session_id = _active_session_id

    if not session_id:
        raise HTTPException(400, "No active learning session. Call /learning/start first.")

    try:
        result = await _post_analysis(f"/learning/sessions/{session_id}/stop", {})
        with _state_lock:
            _active_session_id = None
        logger.info("Learning session stopped: %s → %s", session_id, result.get("status"))
        return {"session_id": session_id, "status": result.get("status"), "result": result}
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Analysis service error: {exc}") from exc


@app.get("/kb")
async def list_kb(project_id: str = "default"):
    """List knowledge-base entries for a project."""
    try:
        return await _get_analysis(f"/learning/kb/{project_id}")
    except httpx.HTTPError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/events")
async def list_events(project_id: str = "default", limit: int = 20):
    """List recent detected events."""
    try:
        return await _get_analysis(f"/events/{project_id}?limit={limit}")
    except httpx.HTTPError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/analysis/health")
async def analysis_health():
    """Proxy the analysis service health check."""
    try:
        return await _get_analysis("/health")
    except httpx.HTTPError as exc:
        raise HTTPException(502, str(exc)) from exc


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8001, reload=False)
