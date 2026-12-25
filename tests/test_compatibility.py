import sqlite3
from contextlib import closing
from pathlib import Path

from vesper.core.events import Request
from vesper.storage.db import open_db
from vesper.storage.sessions import Sessions


def test_restore_v01_snapshot(tmp_path):
    fixture = Path(__file__).parent / "fixtures" / "v0_1.sql"
    with closing(sqlite3.connect(tmp_path / "state.db")) as db:
        db.executescript(fixture.read_text(encoding="utf-8"))
    with open_db(tmp_path) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        store = Sessions(db)
        assert [r.status for r in store.history("sample")] == ["completed", "cancelled"]
        messages = store.begin(Request("sample", "new", "fake", "echo", "next"))
        assert [msg["content"] for msg in messages] == ["Sample 0", "Sample reply 0", "next"]
