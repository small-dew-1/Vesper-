import asyncio
from dataclasses import replace

import pytest

from vesper.core.events import Finished, Request, Started, TextDelta
from vesper.core.session import Conversation
from vesper.providers.fake import FakeProvider
from vesper.storage.db import open_db
from vesper.storage.sessions import Sessions

REQ = Request("s", "one", "fake", "echo", "hi")


@pytest.fixture
def store(tmp_path):
    with open_db(tmp_path) as db:
        yield Sessions(db)


async def test_cancel_twice_and_continue(store):
    provider = FakeProvider(delay=10)
    chat = Conversation(store, provider)
    seen = []
    async with asyncio.timeout(2):
        async for event in chat.send(REQ):
            seen.append(event)
            if isinstance(event, TextDelta):
                chat.cancel("one")
                chat.cancel("one")
    assert seen[:2] == [Started("one"), TextDelta("收到：")]
    assert len(seen) == 3 and seen[-1].status == "cancelled"
    assert store.history("s")[0].reply == "收到："
    provider.delay = 0
    assert [e async for e in chat.send(replace(REQ, request_id="two"))][-1] == Finished("completed")


async def test_failure_excluded_from_future_context(store):
    chat = Conversation(store, FakeProvider(fail=True))
    events = [e async for e in chat.send(REQ)]
    assert events[-1].status == "failed"
    assert len(store.begin(replace(REQ, request_id="two"))) == 1


async def test_cancel_before_first_chunk(store):
    chat = Conversation(store, FakeProvider())
    stream = chat.send(REQ)
    assert await anext(stream) == Started("one")
    chat.cancel("one")
    assert [e.status async for e in stream] == ["cancelled"]


async def test_consumer_disconnect(store):
    chat = Conversation(store, FakeProvider())
    stream = chat.send(REQ)
    await anext(stream)
    await anext(stream)
    await stream.aclose()
    assert store.history("s")[0].status == "cancelled"


async def test_lease_loss(tmp_path, monkeypatch):
    now = 1
    monkeypatch.setattr("vesper.core.session.RENEW_SECONDS", 0)
    with open_db(tmp_path) as db:
        store = Sessions(db, lambda: now)
        chat = Conversation(store, FakeProvider())
        stream = chat.send(REQ)
        await anext(stream)
        now = 65
        assert [e.status async for e in stream] == ["interrupted"]
        assert store.history("s")[0].status == "interrupted"
