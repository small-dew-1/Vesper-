PRAGMA user_version=1;
BEGIN TRANSACTION;
CREATE TABLE messages (
    turn_id INTEGER NOT NULL REFERENCES turns(id),
    position INTEGER NOT NULL CHECK(position IN (0,1)),
    content TEXT NOT NULL,
    PRIMARY KEY (turn_id, position)
);
INSERT INTO "messages" VALUES(1,0,'Sample 0');
INSERT INTO "messages" VALUES(1,1,'Sample reply 0');
INSERT INTO "messages" VALUES(2,0,'Sample 1');
INSERT INTO "messages" VALUES(2,1,'Sample reply 1');
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    title TEXT NOT NULL,
    updated_at REAL NOT NULL
);
INSERT INTO "sessions" VALUES('sample','fake','echo','Sample 0',1780000000.0);
CREATE TABLE turns (
    id INTEGER PRIMARY KEY,
    request_id TEXT UNIQUE NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    status TEXT NOT NULL CHECK (status IN ('running','completed','cancelled','failed','interrupted')),
    created_at REAL NOT NULL,
    lease_until REAL,
    CHECK ((status = 'running') = (lease_until IS NOT NULL))
);
INSERT INTO "turns" VALUES(1,'sample-0','sample','completed',1780000000.0,NULL);
INSERT INTO "turns" VALUES(2,'sample-1','sample','cancelled',1780000000.0,NULL);
CREATE UNIQUE INDEX one_active_turn ON turns(session_id) WHERE status='running';
CREATE INDEX recent_turns ON turns(session_id, status, id);
COMMIT;
