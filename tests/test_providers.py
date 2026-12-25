import pytest

from vesper.providers.base import ProviderError
from vesper.providers.fake import FakeProvider


async def test_offline_stream():
    messages = [{"role": "user", "content": "你好🌙"}]
    chunks = [text async for text in FakeProvider().stream("echo", messages)]
    assert chunks == ["收到：", "你", "好", "🌙"]


async def test_simulated_disconnect():
    messages = [{"role": "user", "content": "abc"}]
    stream = FakeProvider(fail=True).stream("echo", messages)
    assert await anext(stream) == "收到："
    with pytest.raises(ProviderError):
        await anext(stream)
