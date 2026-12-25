from dataclasses import replace

import pytest

from vesper.app.bootstrap import open_app
from vesper.core.events import Request
from vesper.core.repository import StorageError
from vesper.providers.base import ProviderError
from vesper.storage.db import open_db
from vesper.storage.sqlite_sessions import SQLiteSessionRepository

REQ = Request("s", "one", "fake", "echo", "previous")
OLD = ("fake", "echo")
NEW = ("deepseek", "new")


def test_failed_switch_does_not_change_selection(tmp_path, monkeypatch):
    monkeypatch.setattr("vesper.settings.ApiEndpoint.saved", lambda self: None)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with open_app(tmp_path) as app:
        app.sessions.start_turn(REQ)
        app.sessions.finish("one", "completed", "done")
        with pytest.raises(ProviderError, match="确认"):
            app.switch_model("s", OLD, *NEW)
        with pytest.raises(ProviderError, match="DEEPSEEK_API_KEY"):
            app.switch_model("s", OLD, *NEW, confirmed=True)
        assert app.sessions.get("s").model == "echo"


def test_switch_is_atomic_and_keeps_prior_attribution(tmp_path):
    with open_db(tmp_path) as db:
        repo = SQLiteSessionRepository(db)
        repo.start_turn(REQ)
        with pytest.raises(StorageError, match="正在"):
            repo.switch_model("s", OLD, NEW)
        repo.finish("one", "completed", "answer")
        repo.switch_model("s", OLD, NEW)
        with pytest.raises(StorageError, match="变化"):
            repo.switch_model("s", OLD, ("fake", "old"))
        with pytest.raises(StorageError):
            repo.start_turn(replace(REQ, request_id="stale"))
        repo.start_turn(replace(REQ, request_id="new", provider=NEW[0], model=NEW[1]))
        repo.finish("new", "completed", "done")
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
    with open_db(tmp_path) as db:
        repo = SQLiteSessionRepository(db)
        assert repo.get("s").model == "new"
        repo.switch_model("s", NEW, OLD)
        assert [
            tuple(row) for row in db.execute("SELECT provider,model FROM runs ORDER BY rowid")
        ] == [OLD, NEW]
        assert [r.reply for r in repo.history("s")] == ["answer", "done"]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_rollback_extension_on_migration_failure(tmp_path, monkeypatch):
    from vesper.storage import db as migration

    with open_db(tmp_path) as db:
        repo = SQLiteSessionRepository(db)
        repo.start_turn(REQ)
        repo.finish("one", "completed", "ok")
        execute = migration.apply_sql

        def fail(db, filename):
            execute(db, filename)
            raise StorageError("migration failed")

        monkeypatch.setattr(migration, "apply_sql", fail)
        with pytest.raises(StorageError, match="migration failed"):
            repo.switch_model("s", OLD, NEW)
        assert repo.get("s").model == "echo"
        assert not db.execute("select 1 from sqlite_master where name='runs'").fetchone()
        assert repo.history("s")[0].reply == "ok"
