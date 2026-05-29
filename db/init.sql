-- MMT-RCA database schema
-- Executed once by the TimescaleDB container on first startup.
-- Extensions, tables, hypertables, and indexes are created idempotently.

-- =============================================================================
-- Extensions
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================================================
-- projects
-- Top-level namespace for all data.
-- =============================================================================

CREATE TABLE IF NOT EXISTS projects (
    id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    name        TEXT        UNIQUE NOT NULL,
    description TEXT,
    config      JSONB       NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- raw_observations
-- Time-series table for every inbound metric/event observation.
-- Converted to a TimescaleDB hypertable on timestamp.
-- =============================================================================

CREATE TABLE IF NOT EXISTS raw_observations (
    id          UUID        NOT NULL DEFAULT uuid_generate_v4(),
    project_id  UUID        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    timestamp   TIMESTAMPTZ NOT NULL,
    source_id   TEXT        NOT NULL,
    attributes  JSONB       NOT NULL,
    raw         JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

SELECT create_hypertable(
    'raw_observations',
    'timestamp',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_raw_obs_project_time
    ON raw_observations (project_id, timestamp DESC);

-- =============================================================================
-- learning_sessions
-- A labelled recording window used to build a knowledge-base entry.
-- =============================================================================

CREATE TABLE IF NOT EXISTS learning_sessions (
    id                UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id        UUID        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    label             TEXT        NOT NULL,
    description       TEXT,
    event_type        TEXT        NOT NULL DEFAULT 'INCIDENT'
                                  CHECK (event_type IN ('NORMAL', 'INCIDENT')),
    tags              TEXT[]      NOT NULL DEFAULT '{}',
    started_at        TIMESTAMPTZ NOT NULL,
    ended_at          TIMESTAMPTZ,
    status            TEXT        NOT NULL DEFAULT 'RECORDING'
                                  CHECK (status IN ('RECORDING', 'PROCESSING', 'DONE', 'ERROR')),
    observation_count INT         NOT NULL DEFAULT 0,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sessions_project
    ON learning_sessions (project_id, created_at DESC);

-- =============================================================================
-- norm_profiles
-- Per-attribute statistical profiles computed from a learning session.
-- per_attribute shape: { "<attr_name>": { "mean": f, "stdev": f, "min": f, "max": f } }
-- =============================================================================

CREATE TABLE IF NOT EXISTS norm_profiles (
    id            UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id    UUID        NOT NULL REFERENCES learning_sessions (id) ON DELETE CASCADE,
    project_id    UUID        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    per_attribute JSONB       NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_norm_profiles_session
    ON norm_profiles (session_id);

-- =============================================================================
-- kb_entries
-- Knowledge-base entries: one per labelled learning session.
-- Stores a compact feature vector and a 512-d embedding for similarity search.
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb_entries (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id      UUID        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    session_id      UUID        REFERENCES learning_sessions (id) ON DELETE SET NULL,
    label           TEXT        NOT NULL,
    description     TEXT,
    event_type      TEXT        NOT NULL DEFAULT 'INCIDENT',
    feature_vector  JSONB       NOT NULL,
    embedding       vector(512),
    norm_profile_id UUID        REFERENCES norm_profiles (id) ON DELETE SET NULL,
    feature_names   TEXT[]      NOT NULL DEFAULT '{}',
    confidence      INT         NOT NULL DEFAULT 0,
    tags            TEXT[]      NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- HNSW index for fast approximate nearest-neighbour search (cosine distance)
CREATE INDEX IF NOT EXISTS idx_kb_entries_embedding_hnsw
    ON kb_entries
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_kb_entries_project
    ON kb_entries (project_id, created_at DESC);

-- =============================================================================
-- detected_events
-- Time-series table for every anomaly detected at runtime.
-- Converted to a TimescaleDB hypertable on timestamp.
-- =============================================================================

CREATE TABLE IF NOT EXISTS detected_events (
    id                      UUID        NOT NULL DEFAULT uuid_generate_v4(),
    project_id              UUID        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    timestamp               TIMESTAMPTZ NOT NULL,
    source_id               TEXT,

    -- Anomaly scoring
    anomaly_score           FLOAT,
    event_type              TEXT        NOT NULL DEFAULT 'UNKNOWN'
                                        CHECK (event_type IN ('KNOWN', 'UNKNOWN', 'NORMAL')),
    status                  TEXT        NOT NULL DEFAULT 'OPEN'
                                        CHECK (status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'FALSE_POSITIVE')),

    -- Knowledge-base match
    best_kb_match_id        UUID        REFERENCES kb_entries (id) ON DELETE SET NULL,
    best_similarity_score   FLOAT,
    top_k_matches           JSONB       NOT NULL DEFAULT '[]',

    -- Anomaly detail
    anomaly_details         JSONB       NOT NULL DEFAULT '{}',
    shap_values             JSONB       NOT NULL DEFAULT '{}',
    contributing_attributes JSONB       NOT NULL DEFAULT '{}',

    -- RCA narrative generated by the LLM
    rca_narrative           TEXT,
    rca_confidence          TEXT        CHECK (rca_confidence IN ('HIGH', 'MEDIUM', 'LOW')),
    rca_actions             JSONB       NOT NULL DEFAULT '[]',

    raw_attributes          JSONB,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

SELECT create_hypertable(
    'detected_events',
    'timestamp',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_detected_events_project_time
    ON detected_events (project_id, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_detected_events_status
    ON detected_events (status);

-- =============================================================================
-- Seed data
-- =============================================================================

INSERT INTO projects (name, description)
VALUES ('default', 'Default project')
ON CONFLICT (name) DO NOTHING;
