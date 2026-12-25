from dataclasses import replace

import pytest

from vesper.core.events import Request
from vesper.storage.db import StorageError, open_db
from vesper.storage.sessions import Sessions

REQ = Request("s", "r", "fake", "echo", "你好🌙")


def test_reopen_and_context(tmp_path, monkeypatch):
    monkeypatch.setenv("VESPER_HOME", str(tmp_path / "晚星"))
    with open_db() as db:
        store = Sessions(db)
        assert store.begin(REQ) == [{"role": "user", "content": "你好🌙"}]
        assert not db.in_transaction
        assert store.finish("r", "completed", "hi")
    with open_db() as db:
        store = Sessions(db)
        assert store.list_sessions()[0].title == REQ.text
        assert store.history("s")[0].reply == "hi"
        assert store.begin(replace(REQ, request_id="two", text="next")) == [
            {"role": "user", "content": REQ.text},
            {"role": "assistant", "content": "hi"},
            {"role": "user", "content": "next"},
        ]
    with open_db(tmp_path / "other") as db:
        assert Sessions(db).list_sessions() == []


def test_busy_duplicate_and_expired_writer(tmp_path):
    now = 1
    with open_db(tmp_path) as db, open_db(tmp_path) as other:
        a, b = Sessions(db, lambda: now), Sessions(other, lambda: now)
        a.begin(REQ)
        with pytest.raises(StorageError, match="重复"):
            b.begin(REQ)
        new = replace(REQ, request_id="two")
        with pytest.raises(StorageError, match="正在回复"):
            b.begin(new)
        b.begin(replace(REQ, session_id="other", request_id="other"))
        now = 51
        assert a.renew("r")
        now = 65
        with pytest.raises(StorageError):
            b.begin(new)
        now = 112
        assert not a.renew("r")
        assert b.begin(new) == [{"role": "user", "content": REQ.text}]
        assert not a.finish("r", "completed", "late")
        assert b.finish("two", "completed", "valid")
        assert not b.finish("two", "completed", "duplicate")
        assert [row.status for row in b.history("s")] == ["interrupted", "completed"]


def test_recent_only(tmp_path):
    with open_db(tmp_path) as db:
        store = Sessions(db)
        for i in range(13):
            store.begin(replace(REQ, request_id=str(i), text=str(i)))
            store.finish(str(i), "completed" if i < 12 else "failed", "reply")
        history = store.begin(REQ)
        assert [m["content"] for m in history[::2]] == [str(i) for i in range(2, 12)] + [REQ.text]
        assert len(history) == 21


def test_invalid_request_and_future_schema(tmp_path):
    with open_db(tmp_path) as db:
        store = Sessions(db)
        with pytest.raises(StorageError, match="找不到"):
            store.get("missing")
        with pytest.raises(StorageError):
            store.begin(replace(REQ, text="  "))
        assert store.list_sessions() == []
        store.begin(REQ)
        with pytest.raises(StorageError, match="模型"):
            store.begin(replace(REQ, request_id="two", model="different"))
        db.execute("PRAGMA user_version=99")
    with pytest.raises(StorageError, match="升级"), open_db(tmp_path):
        pass
