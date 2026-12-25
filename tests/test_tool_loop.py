import asyncio
from dataclasses import replace

import pytest

from vesper.agents.registry import AgentDefinition
from vesper.app.bootstrap import Backend, VesperApp, open_app
from vesper.core.events import (
    CheckpointSaved,
    Finished,
    Request,
    Started,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from vesper.core.repository import StorageError
from vesper.providers.base import BaseProvider, ProviderError
from vesper.providers.registry import ProviderSpec
from vesper.providers.schemas import ModelCapabilities, ModelCompleted, ModelText
from vesper.tools.base import ToolCall

REQ = Request("s", "run", "demo", "m", "time")
CALL = ToolCall("c", "get_current_time", "{}")


class Script(BaseProvider):
    capabilities = ModelCapabilities(tool_calling=True)

    def __init__(self, mode):
        self.mode = mode

    async def stream_events(self, request):
        if not request.rounds or self.mode == "duplicate":
            yield ModelCompleted((CALL,))
        elif self.mode == "fail":
            raise ProviderError("offline")
        elif self.mode == "wait":
            await asyncio.sleep(10)
        else:
            yield ModelText(request.rounds[0].results[0].content)
            yield ModelCompleted()


def build(original, mode):
    spec = ProviderSpec("demo", lambda _: Script(mode))
    app = VesperApp(original.sessions, {"demo": Backend("demo", provider=spec)})
    return app.connect("demo", "m", "tools")


async def test_restart_after_failed_model_no_reexecution(tmp_path):
    with open_app(tmp_path) as app:
        events = [e async for e in build(app, "fail").send(REQ)]
        assert events == [
            Started("run"),
            ToolStarted("c", "get_current_time"),
            ToolFinished("c", "get_current_time"),
            CheckpointSaved(1),
            Finished("failed", "offline"),
        ]
        assert events[-2].payload is None
    with open_app(tmp_path) as app:
        journal = app.sessions.journal
        retry = journal.latest("s")
        runtime = build(app, "ok")
        with pytest.raises(StorageError):
            await anext(runtime.send(replace(retry, resume_payload="forged")))
        events = [e async for e in runtime.send(retry)]
        assert [type(e) for e in events] == [Started, TextDelta, Finished]
        assert events[1].text in retry.resume_payload
        assert events[-1].status == "completed"
        assert [r.status for r in app.sessions.history("s")] == ["failed", "completed"]
        with pytest.raises(StorageError):
            journal.latest("s")
        with pytest.raises(StorageError):
            await anext(runtime.send(replace(retry, request_id="late")))


async def test_cancel_after_checkpoint(tmp_path):
    with open_app(tmp_path) as app:
        runtime = build(app, "wait")
        async with asyncio.timeout(2):
            async for event in runtime.send(REQ):
                if isinstance(event, CheckpointSaved):
                    runtime.cancel("run")
        assert event.status == "cancelled"
        assert app.sessions.journal.latest("s").resume_from == "run"


async def test_ambiguous_tool_blocks_replay(tmp_path):
    with open_app(tmp_path) as app:
        store = app.sessions
        store.start_turn(replace(REQ, agent="tools"))
        store.journal.record("run", CheckpointSaved(1, "{}"))
        store.journal.record("run", ToolStarted("c", "get_current_time"))
        store.finish("run", "interrupted", "")
        with pytest.raises(StorageError):
            store.journal.latest("s")


async def test_duplicate_calls_blocked(tmp_path):
    with open_app(tmp_path) as app:
        events = [e async for e in build(app, "duplicate").send(REQ)]
        assert sum(isinstance(e, ToolStarted) for e in events) == 1
        assert events[-1].status == "failed" and "重复" in events[-1].detail


async def test_step_budget_and_missing_permission(tmp_path):
    with open_app(tmp_path) as app:
        for name, tool, budget, hint in [
            ("small", "get_current_time", 1, "预算"),
            ("empty", None, 2, "无权"),
        ]:
            spec = ProviderSpec("demo", lambda _: Script("ok"))
            instance = VesperApp(app.sessions, {"demo": Backend("demo", provider=spec)})
            instance.agents.register(
                AgentDefinition(name, tools=(tool,) if tool else (), max_steps=budget),
                instance.agents.tool_agent,
            )
            chat = instance.connect("demo", "m", name)
            events = [e async for e in chat.send(replace(REQ, request_id=name))]
            assert events[-1].status == "failed" and hint in events[-1].detail
            assert not any(isinstance(e, ToolFinished) for e in events)
