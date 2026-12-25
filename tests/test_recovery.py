import json
from dataclasses import asdict, replace

import pytest

from vesper.agents.registry import AgentDefinition
from vesper.app.bootstrap import open_app
from vesper.core.events import CheckpointSaved, Finished, Request, TextDelta, ToolStarted
from vesper.core.repository import StorageError
from vesper.providers.schemas import ToolRound
from vesper.tools.base import ToolCall, ToolResult


def saved_call(name):
    batch = ToolRound("", (ToolResult(ToolCall("a", name, "{}"), "12:00"),))
    return json.dumps({"version": 1, "rounds": [asdict(batch)]})


async def test_expired_lease_checkpoint_and_late_writer(tmp_path):
    now = 100
    req = Request("s", "old", "fake", "echo", "几点了", "tools")
    with open_app(tmp_path) as app:
        repo = app.sessions
        repo.clock = repo.journal.clock = lambda: now
        repo.start_turn(req)
        repo.journal.record("old", CheckpointSaved(1, saved_call("get_current_time")))
        with pytest.raises(StorageError):
            app.resume_run("s")
        now += 61
        with pytest.raises(StorageError):
            repo.journal.record("old", ToolStarted("late", "x"))
    with open_app(tmp_path) as app:
        runtime, retry = app.resume_run("s")
        events = [e async for e in runtime.send(retry)]
        assert events[-2:] == [TextDelta("当前时间：12:00"), Finished("completed")]
        assert [r.status for r in app.sessions.history("s")] == ["interrupted", "completed"]
        assert not app.sessions.finish("old", "completed", "late")


async def test_resume_checks_current_tool_permissions(tmp_path):
    with open_app(tmp_path) as app:
        app.agents.register(AgentDefinition("limited"), app.agents.tool_agent)
        repo = app.sessions
        req = Request("s", "old", "fake", "echo", "time", "limited")
        repo.start_turn(req)
        repo.journal.record("old", CheckpointSaved(1, saved_call("get_current_time")))
        repo.finish("old", "failed", "")
        runtime, retry = app.resume_run("s")
        events = [e async for e in runtime.send(retry)]
        assert events[-1].status == "failed" and "未授权" in events[-1].detail
        assert "12:00" not in str(events)


def test_switched_session_cannot_resume_different_backend(tmp_path):
    with open_app(tmp_path) as app:
        repo = app.sessions
        req = Request("s", "old", "fake", "echo", "time", "tools")
        repo.start_turn(req)
        repo.journal.record("old", CheckpointSaved(1, saved_call("get_current_time")))
        repo.finish("old", "failed", "")
        retry = repo.journal.latest("s")
        repo.switch_model("s", ("fake", "echo"), ("deepseek", "other"))
        with pytest.raises(StorageError):
            app.resume_run("s")
        with pytest.raises(StorageError):
            repo.start_turn(replace(retry, provider="deepseek", model="other"))
