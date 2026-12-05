CREATE TABLE IF NOT EXISTS arbedge_streams (
    source TEXT PRIMARY KEY,
    sequence BIGINT NOT NULL DEFAULT 0,
    state JSONB
);
CREATE TABLE IF NOT EXISTS arbedge_snapshots (
    source TEXT NOT NULL REFERENCES arbedge_streams(source),
    snapshot_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    payload JSONB NOT NULL,
    sequence BIGINT NOT NULL,
    PRIMARY KEY (source, snapshot_id)
);
CREATE TABLE IF NOT EXISTS arbedge_events (
    source TEXT NOT NULL REFERENCES arbedge_streams(source),
    sequence BIGINT NOT NULL,
    payload JSONB NOT NULL,
    PRIMARY KEY (source, sequence)
);
