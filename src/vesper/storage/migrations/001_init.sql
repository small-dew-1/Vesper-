CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    title TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE turns (
    id INTEGER PRIMARY KEY,
    request_id TEXT UNIQUE NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    status TEXT NOT NULL CHECK (status IN ('running','completed','cancelled','failed','interrupted')),
    created_at REAL NOT NULL,
    lease_until REAL,
    CHECK ((status = 'running') = (lease_until IS NOT NULL))
);
CREATE UNIQUE INDEX one_active_turn ON turns(session_id) WHERE status='running';
CREATE INDEX recent_turns ON turns(session_id, status, id);

CREATE TABLE messages (
    turn_id INTEGER NOT NULL REFERENCES turns(id),
    position INTEGER NOT NULL CHECK(position IN (0,1)),
    content TEXT NOT NULL,
    PRIMARY KEY (turn_id, position)
);
