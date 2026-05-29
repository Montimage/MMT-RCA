# MMT-RCA — convenience targets
# Usage: make <target>

COMPOSE      = docker compose
COMPOSE_DEV  = docker compose -f docker-compose.yml -f docker-compose.dev.yml
DB_CONTAINER = mmt-rca-db-1
PSQL         = psql -U mmt_rca -d mmt_rca

.PHONY: up down logs ps restart-analysis restart-collector restart-simulator db-shell ollama-pull smoke-test build-kb scenario clean help

## Start all services in detached mode
up:
	$(COMPOSE) up -d

## Start all services in dev mode (hot reload, source mounts)
up-dev:
	$(COMPOSE_DEV) up -d

## Stop all services
down:
	$(COMPOSE) down

## Stop all services and remove volumes (destructive)
down-volumes:
	$(COMPOSE) down -v

## Follow logs for all services (Ctrl-C to stop)
logs:
	$(COMPOSE) logs -f

## Follow logs for a single service: make logs-SERVICE (e.g. make logs-analysis)
logs-%:
	$(COMPOSE) logs -f $*

## Show status of all containers
ps:
	$(COMPOSE) ps

## Restart the analysis service
restart-analysis:
	$(COMPOSE) restart analysis

## Restart the collector service
restart-collector:
	$(COMPOSE) restart collector

## Open a psql shell on the running db container
db-shell:
	$(COMPOSE) exec db $(PSQL)

## Pull (or update) the Ollama model defined by OLLAMA_MODEL (default: llama3.1)
ollama-pull:
	$(COMPOSE) exec ollama ollama pull $${OLLAMA_MODEL:-llama3.1}

## Restart the simulator service
restart-simulator:
	$(COMPOSE) restart simulator

## Run the quick smoke test (direct HTTP, no MQTT needed)
smoke-test:
	./scripts/smoke_test.sh

## Build the knowledge base by recording all 5 scenarios (60s each)
## Usage: make build-kb  or  make build-kb RECORD=120
build-kb:
	./scripts/build_kb.sh $${RECORD:-60}

## Switch simulator scenario: make scenario S=dos
## Scenarios: normal, dos, malware, traffic_delay, resource_exhaustion
scenario:
	curl -sf -X POST http://localhost:8001/scenario \
	  -H "Content-Type: application/json" \
	  -d '{"scenario":"$(S)"}' | jq .

## Remove stopped containers, dangling images, and build cache
clean:
	$(COMPOSE) down --remove-orphans
	docker image prune -f
	docker builder prune -f

## Show this help
help:
	@grep -E '^##' $(MAKEFILE_LIST) | sed 's/^## //'
