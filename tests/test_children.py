import asyncio

import pytest

from vesper.agents.base import AgentError, AgentText, BaseAgent
from vesper.agents.registry import AgentDefinition
from vesper.app.bootstrap import open_app
from vesper.core.events import Request
from vesper.core.repository import StorageError

ROOT = Request("s", "parent", "fake", "echo", "private")


async def test_named_children_isolate_history_and_share_root_lease(tmp_path):
    class Worker(BaseAgent):
        async def run(self, request):
            assert request.snapshot.entries == (("system", "Review"), ("user", request.text))
            await asyncio.sleep(0)
            yield AgentText(request.text.upper())

    with open_app(tmp_path) as app:
        app.agents.register(AgentDefinition("review", "Review"), lambda *_: Worker())
        app.sessions.start_turn(ROOT)
        results = await asyncio.gather(
            *(app.run_child("parent", "review", msg) for msg in ("a", "b"))
        )
        assert results == ["A", "B"]
        with pytest.raises(AgentError):
            await app.run_child("parent", "tools", "time")
        assert app.sessions.finish("parent", "completed", "done")
        assert len(app.sessions.history("s")) == 1
        rows = app.sessions.db.execute(
            "SELECT agent,child_status FROM runs WHERE parent_id='parent'"
        )
        assert [tuple(r) for r in rows] == [("review", "completed")] * 2
        with pytest.raises(StorageError):
            await app.run_child("parent", "review", "late")


async def test_cancel_child_keeps_parent_active(tmp_path):
    started = asyncio.Event()

    class Worker(BaseAgent):
        async def run(self, request):
            started.set()
            await asyncio.sleep(60)
            yield AgentText("late")

    with open_app(tmp_path) as app:
        app.agents.register(AgentDefinition("slow"), lambda *_: Worker())
        app.sessions.start_turn(ROOT)
        child = asyncio.create_task(app.run_child("parent", "slow", "work"))
        await asyncio.wait_for(started.wait(), timeout=2)
        child.cancel()
        with pytest.raises(asyncio.CancelledError):
            await child
        assert (
            app.sessions.db.execute(
                "SELECT child_status FROM runs WHERE parent_id='parent'"
            ).fetchone()[0]
            == "cancelled"
        )
        assert app.sessions.finish("parent", "completed", "done")
