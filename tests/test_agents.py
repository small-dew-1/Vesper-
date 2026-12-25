import inspect
from dataclasses import replace

import pytest

from vesper.agents.base import AgentText, BaseAgent
from vesper.agents.chat import ChatAgent
from vesper.context.base import BaseContextBuilder
from vesper.context.builder import SlidingWindowContextBuilder
from vesper.core.events import Finished, Request, Started, TextDelta
from vesper.core.runtime import ConversationRuntime
from vesper.providers.base import BaseProvider
from vesper.providers.fake import FakeProvider
from vesper.providers.schemas import ModelCompleted, ModelText
from vesper.storage.db import open_db
from vesper.storage.sqlite_sessions import SQLiteSessionRepository

REQ = Request("session", "first", "fake", "echo", "hello")


@pytest.fixture
def repo(tmp_path):
    with open_db(tmp_path) as db:
        yield SQLiteSessionRepository(db)


async def test_agent_substitution_needs_no_model(repo):
    assert inspect.isabstract(BaseAgent)

    class LocalAgent(BaseAgent):
        async def run(self, request):
            assert request == REQ
            yield AgentText("local")

    runtime = ConversationRuntime(repo, LocalAgent())
    assert [event async for event in runtime.send(REQ)] == [
        Started("first"),
        TextDelta("local"),
        Finished("completed"),
    ]
    assert repo.history("session")[0].reply == "local"


async def test_model_inputs_across_turns(repo):
    inputs = []

    class RecordingProvider(BaseProvider):
        async def stream_events(self, request):
            inputs.append(request)
            yield ModelText("answer")
            yield ModelCompleted()

    runtime = ConversationRuntime(
        repo, ChatAgent(RecordingProvider(), SlidingWindowContextBuilder(repo))
    )
    for req in (REQ, replace(REQ, request_id="second", text="more")):
        assert [e async for e in runtime.send(req)][-1] == Finished("completed")
    assert len(inputs) == 2
    assert inputs[1].model == "echo"
    assert inputs[1].messages == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "answer"},
        {"role": "user", "content": "more"},
    ]


async def test_context_failure_does_not_leak_or_lock(repo, caplog):
    class BadContext(BaseContextBuilder):
        def build(self, request):
            raise RuntimeError("private-context")

    agent = ChatAgent(FakeProvider(), BadContext())
    runtime = ConversationRuntime(repo, agent)
    events = [e async for e in runtime.send(REQ)]
    assert events[-1].status == "failed"
    assert "private-context" not in str(events) + caplog.text
    assert repo.history(REQ.session_id)[0].status == "failed"
    repo.start_turn(replace(REQ, request_id="second"))


async def test_agent_closed_on_consumer_disconnect(repo):
    closed = False

    class Endless(BaseAgent):
        async def run(self, request):
            nonlocal closed
            try:
                while True:
                    yield AgentText("part")
            finally:
                closed = True

    stream = ConversationRuntime(repo, Endless()).send(REQ)
    await anext(stream)
    await anext(stream)
    await stream.aclose()
    assert closed
    [turn] = repo.history(REQ.session_id)
    assert (turn.status, turn.reply) == ("cancelled", "part")
