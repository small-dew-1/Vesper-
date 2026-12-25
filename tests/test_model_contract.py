import inspect
from contextlib import aclosing

import pytest

from vesper.providers.base import BaseProvider, ProviderError
from vesper.providers.deepseek import DeepSeekProvider
from vesper.providers.fake import FakeProvider
from vesper.providers.schemas import ModelCompleted, ModelRequest, ModelText

REQUEST = ModelRequest("echo", [{"role": "user", "content": "🌙"}])


async def test_stream_contract():
    assert inspect.isabstract(BaseProvider)
    assert issubclass(DeepSeekProvider, BaseProvider)
    assert issubclass(FakeProvider, BaseProvider)
    assert [ev async for ev in FakeProvider().stream_events(REQUEST)] == [
        ModelText("收到："),
        ModelText("🌙"),
        ModelCompleted(),
    ]


@pytest.mark.parametrize(
    "events",
    [
        [ModelText("missing end")],
        [ModelCompleted(), ModelCompleted()],
        [ModelCompleted(), ModelText("late")],
    ],
)
async def test_invalid_provider_termination(events):
    class BrokenProvider(BaseProvider):
        async def stream_events(self, request):
            for event in events:
                yield event

    with pytest.raises(ProviderError):
        async for _ in BrokenProvider().stream_text(REQUEST):
            pass


async def test_closing_text_iterator_closes_transport():
    closed = False

    class Probe(BaseProvider):
        async def stream_events(self, request):
            nonlocal closed
            try:
                yield ModelText("first")
                yield ModelCompleted()
            finally:
                closed = True

    async with aclosing(Probe().stream_text(REQUEST)) as stream:
        assert await anext(stream) == "first"
    assert closed
