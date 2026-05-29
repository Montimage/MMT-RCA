#!/usr/bin/env bash
# =============================================================================
# build_kb.sh — Automated knowledge base builder
#
# Walks through each scenario in sequence:
#   1. Switches the simulator to that scenario
#   2. Opens a learning session in the analysis service
#   3. Waits RECORD_SECONDS for observations to accumulate
#   4. Closes the session → analysis service builds the KB entry
#
# Usage:
#   ./scripts/build_kb.sh [RECORD_SECONDS]
#
# Default recording window: 60 seconds per scenario.
# Increase for more robust feature vectors (recommended: 120+).
# =============================================================================

set -euo pipefail

SIMULATOR_URL="${SIMULATOR_URL:-http://localhost:8001}"
ANALYSIS_URL="${ANALYSIS_URL:-http://localhost:8000}"
RECORD_SECONDS="${1:-60}"
PROJECT_ID="default"

# Colour helpers
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()    { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

require_cmd() { command -v "$1" &>/dev/null || error "Required command not found: $1"; }
require_cmd curl
require_cmd jq

# ---------------------------------------------------------------------------
# Wait for services
# ---------------------------------------------------------------------------
info "Waiting for analysis service at ${ANALYSIS_URL}…"
for i in $(seq 1 30); do
  if curl -sf "${ANALYSIS_URL}/health" | jq -e '.status == "ok" or .status == "degraded"' > /dev/null 2>&1; then
    info "Analysis service ready."
    break
  fi
  [ "$i" -eq 30 ] && error "Analysis service not reachable after 30s. Is the stack running? (make up)"
  sleep 2
done

info "Waiting for simulator at ${SIMULATOR_URL}…"
for i in $(seq 1 20); do
  if curl -sf "${SIMULATOR_URL}/status" > /dev/null 2>&1; then
    info "Simulator ready."
    break
  fi
  [ "$i" -eq 20 ] && error "Simulator not reachable. Is the stack running? (make up)"
  sleep 2
done

# ---------------------------------------------------------------------------
# Scenarios to learn
# ---------------------------------------------------------------------------
SCENARIOS=("normal" "dos" "malware" "traffic_delay" "resource_exhaustion")

info "Will record ${RECORD_SECONDS}s per scenario."
info "Scenarios: ${SCENARIOS[*]}"
echo

# ---------------------------------------------------------------------------
# Per-scenario loop
# ---------------------------------------------------------------------------
for scenario in "${SCENARIOS[@]}"; do

  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  info "Scenario: ${scenario}"

  # 1. Switch simulator to this scenario
  SWITCH=$(curl -sf -X POST "${SIMULATOR_URL}/scenario" \
    -H "Content-Type: application/json" \
    -d "{\"scenario\":\"${scenario}\"}")
  info "Simulator switched → $(echo "$SWITCH" | jq -r '.label')"

  # 2. Start learning session via simulator proxy
  SESSION=$(curl -sf -X POST "${SIMULATOR_URL}/learning/start" \
    -H "Content-Type: application/json" \
    -d "{\"project_id\":\"${PROJECT_ID}\",\"scenario\":\"${scenario}\"}")
  SESSION_ID=$(echo "$SESSION" | jq -r '.session_id')
  LABEL=$(echo "$SESSION"     | jq -r '.label')
  info "Learning session started: ${SESSION_ID}"
  info "Label: ${LABEL}"

  # 3. Record
  info "Recording for ${RECORD_SECONDS}s…"
  for s in $(seq 1 "$RECORD_SECONDS"); do
    printf "\r  [%3d/%3d]" "$s" "$RECORD_SECONDS"
    sleep 1
  done
  echo

  # 4. Stop session → build KB entry
  info "Stopping session and building KB entry…"
  STOP=$(curl -sf -X POST "${SIMULATOR_URL}/learning/stop" \
    -H "Content-Type: application/json" \
    -d "{}")
  STATUS=$(echo "$STOP" | jq -r '.status // "unknown"')
  info "Session status: ${STATUS}"
  echo

done

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Knowledge base build complete!"
echo
info "KB entries:"
curl -sf "${ANALYSIS_URL}/learning/kb/${PROJECT_ID}" | \
  jq -r '.[] | "  [\(.event_type)] \(.label)  (confidence=\(.confidence))"'

echo
info "Switching simulator back to normal monitoring mode…"
curl -sf -X POST "${SIMULATOR_URL}/scenario" \
  -H "Content-Type: application/json" \
  -d '{"scenario":"normal"}' > /dev/null

info "Done. The platform will now match live events against the knowledge base."
info "Watch events at: ${ANALYSIS_URL}/events/${PROJECT_ID}"
