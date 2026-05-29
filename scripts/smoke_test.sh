#!/usr/bin/env bash
# =============================================================================
# smoke_test.sh — Quick end-to-end test using direct HTTP (no MQTT needed)
#
# Tests the analysis service by sending crafted observations directly.
# Useful to verify the stack is working before running the full simulator.
# =============================================================================

set -euo pipefail
ANALYSIS_URL="${ANALYSIS_URL:-http://localhost:8000}"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
info()  { echo -e "${GREEN}✓${NC}  $*"; }
warn()  { echo -e "${YELLOW}!${NC}  $*"; }
fail()  { echo -e "${RED}✗${NC}  $*"; exit 1; }
title() { echo; echo -e "${YELLOW}══ $* ══${NC}"; }

require_cmd() { command -v "$1" &>/dev/null || fail "Required: $1"; }
require_cmd curl; require_cmd jq

# ---------------------------------------------------------------------------
title "1. Health check"
HEALTH=$(curl -sf "${ANALYSIS_URL}/health") || fail "Analysis service unreachable at ${ANALYSIS_URL}"
STATUS=$(echo "$HEALTH" | jq -r '.status')
OLLAMA=$(echo "$HEALTH" | jq -r '.ollama')
DB=$(echo "$HEALTH"     | jq -r '.db')
info "Status: ${STATUS} | DB: ${DB} | Ollama: ${OLLAMA}"
[ "$DB" = "true" ] || warn "Database not reachable — some features may fail"

# ---------------------------------------------------------------------------
title "2. Normal observation (should be NORMAL or low anomaly)"
NORMAL=$(curl -sf -X POST "${ANALYSIS_URL}/analyze" \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "default",
    "observation": {
      "timestamp": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
      "source_id": "smoke-test-gw",
      "attributes": {
        "cpu": 0.35, "ram": 0.55, "nb_conn": 75,
        "ms_delay": 180, "recv_rate": 95, "pub_rate": 88, "disk": 0.50
      }
    }
  }')
EVENT_TYPE=$(echo "$NORMAL" | jq -r '.event_type')
SCORE=$(echo "$NORMAL"      | jq -r '.anomaly_score')
info "event_type=${EVENT_TYPE}  anomaly_score=${SCORE}"

# ---------------------------------------------------------------------------
title "3. DoS observation (should be UNKNOWN or KNOWN with high anomaly)"
DOS=$(curl -sf -X POST "${ANALYSIS_URL}/analyze" \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "default",
    "observation": {
      "timestamp": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
      "source_id": "smoke-test-gw",
      "attributes": {
        "cpu": 0.93, "ram": 0.30, "nb_conn": 530,
        "ms_delay": 1900, "recv_rate": 4, "pub_rate": 360, "disk": 0.55
      }
    }
  }')
EVENT_TYPE=$(echo "$DOS" | jq -r '.event_type')
SCORE=$(echo "$DOS"      | jq -r '.anomaly_score')
NARRATIVE=$(echo "$DOS"  | jq -r '.rca_narrative // "N/A"' | head -c 200)
CONF=$(echo "$DOS"       | jq -r '.rca_confidence')
CONTRIB=$(echo "$DOS"    | jq -r '.contributing_attributes | to_entries | sort_by(-.value) | .[0:3] | map("\(.key)=\(.value|.*100|round/100)") | join(", ")')
info "event_type=${EVENT_TYPE}  anomaly_score=${SCORE}  confidence=${CONF}"
info "Top attributes: ${CONTRIB}"
echo  "   Narrative: ${NARRATIVE}…"

# ---------------------------------------------------------------------------
title "4. Resource exhaustion observation"
EXHAUST=$(curl -sf -X POST "${ANALYSIS_URL}/analyze" \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "default",
    "observation": {
      "timestamp": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
      "source_id": "smoke-test-gw",
      "attributes": {
        "cpu": 0.97, "ram": 0.03, "nb_conn": 82,
        "ms_delay": 680, "recv_rate": 55, "pub_rate": 50, "disk": 0.88
      }
    }
  }')
EVENT_TYPE=$(echo "$EXHAUST" | jq -r '.event_type')
SCORE=$(echo "$EXHAUST"      | jq -r '.anomaly_score')
NARRATIVE=$(echo "$EXHAUST"  | jq -r '.rca_narrative // "N/A"' | head -c 200)
info "event_type=${EVENT_TYPE}  anomaly_score=${SCORE}"
echo  "   Narrative: ${NARRATIVE}…"

# ---------------------------------------------------------------------------
title "5. Recent events"
EVENTS=$(curl -sf "${ANALYSIS_URL}/events/default?limit=5")
COUNT=$(echo "$EVENTS" | jq 'length')
info "${COUNT} event(s) in DB so far"
echo "$EVENTS" | jq -r '.[] | "  [\(.event_type)] score=\(.anomaly_score|.*100|round/100) \(.rca_narrative // "" | .[0:80])"' 2>/dev/null || true

echo
info "Smoke test complete. Stack is operational."
[ "$OLLAMA" != "true" ] && warn "Ollama not available — narratives will be empty until model is loaded." || true
