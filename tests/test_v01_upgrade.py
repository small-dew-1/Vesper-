"""Exercise the current app against a real v0.1.0 schema without a migration."""

import sqlite3
from contextlib import closing
from pathlib import Path

from vesper.app.bootstrap import open_app
from vesper.core.events import Finished, Request


def schema(db):
    return db.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()


async def test_old_database_round_trip(tmp_path):
    fixture = Path(__file__).parent / "fixtures" / "v0_1.sql"
    database = tmp_path / "state.db"
    with closing(sqlite3.connect(database)) as db:
        db.executescript(fixture.read_text(encoding="utf-8"))
        original = schema(db)
        old_messages = db.execute("SELECT * FROM messages ORDER BY turn_id, position").fetchall()

    with open_app(tmp_path) as app:
        session = app.sessions.get("sample")
        runtime = app.connect(session.provider, session.model)
        req = Request(session.id, "new", session.provider, session.model, "续聊")
        assert [e async for e in runtime.send(req)][-1] == Finished("completed")

    with closing(sqlite3.connect(database)) as db:
        assert schema(db) == original
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        messages = db.execute("SELECT * FROM messages ORDER BY turn_id, position").fetchall()
        assert messages == old_messages + [(3, 0, "续聊"), (3, 1, "收到：续聊")]
