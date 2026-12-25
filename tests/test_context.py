from dataclasses import replace

import pytest

from vesper.context.builder import SlidingWindowContextBuilder
from vesper.core.events import Request
from vesper.core.repository import SessionRepository
from vesper.storage.db import open_db
from vesper.storage.sessions import SQLiteSessionRepository

REQ = Request("s", "r", "fake", "echo", "当前输入")


def test_window_is_configurable_without_sqlite():
    class History:
        def recent_completed(self, session_id, limit):
            assert (session_id, limit) == ("s", 3)
            return [{"role": "user", "content": "past"}, {"role": "assistant", "content": "reply"}]

    builder = SlidingWindowContextBuilder(History(), max_turns=3)
    assert [m["content"] for m in builder.build(REQ)] == ["past", "reply", REQ.text]
    with pytest.raises(ValueError):
        SlidingWindowContextBuilder(History(), max_turns=-1)


def test_read_only_history_and_current_turn(tmp_path):
    with open_db(tmp_path) as db:
        repo = SQLiteSessionRepository(db)
        assert isinstance(repo, SessionRepository)
        for i, status in enumerate(("completed", "completed", "cancelled", "failed")):
            repo.start_turn(replace(REQ, request_id=str(i), text=str(i)))
            repo.finish(str(i), status, "answer")
        repo.start_turn(replace(REQ, session_id="other", request_id="private", text="private"))
        repo.finish("private", "completed", "secret")
        repo.start_turn(REQ)
        assert not db.in_transaction
        assert [m["content"] for m in SlidingWindowContextBuilder(repo, 1).build(REQ)] == [
            "1",
            "answer",
            REQ.text,
        ]
        assert SlidingWindowContextBuilder(repo, 0).build(REQ) == [
            {"role": "user", "content": REQ.text}
        ]
        assert len(repo.history("s")) == 5
