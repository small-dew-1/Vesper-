-- Optional execution journal. Keep the original three tables readable by v0.1.x.
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    turn_request TEXT NOT NULL REFERENCES turns(request_id),
    parent_id TEXT REFERENCES runs(id),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    agent TEXT NOT NULL,
    resumed_from TEXT REFERENCES runs(id),
    child_status TEXT,
    CHECK ((parent_id IS NULL) = (child_status IS NULL))
);
CREATE INDEX IF NOT EXISTS runs_by_turn ON runs(turn_request);
CREATE TABLE IF NOT EXISTS run_steps (
    run_id TEXT NOT NULL REFERENCES runs(id),
    sequence INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (run_id, sequence)
);
