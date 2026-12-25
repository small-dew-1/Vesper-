import asyncio
import json

import httpx
import pytest

from vesper.config import create_provider
from vesper.core.events import Request
from vesper.core.session import Conversation
from vesper.providers.base import ProviderError
from vesper.providers.deepseek import ENDPOINT, DeepSeekProvider
from vesper.storage.db import open_db
from vesper.storage.sessions import Sessions

KEY = "dummy-never-print-this-123456"
HEADERS = {"content-type": "text/event-stream"}
MESSAGES = [{"role": "user", "content": "hello"}]


def event(text=None, reason=None):
    choice = {"delta": {"content": text, "reasoning_content": "hidden"}, "finish_reason": reason}
    return "data: " + json.dumps({"choices": [choice]}) + "\n\n"


DONE = "data: [DONE]\n\n"


def provider(response):
    def handle(request):
        assert str(request.url) == ENDPOINT
        assert request.headers["Authorization"] == "Bearer " + KEY
        assert json.loads(request.content) == {
            "model": "test",
            "messages": MESSAGES,
            "stream": True,
        }
        if isinstance(response, Exception):
            raise response
        return response

    return DeepSeekProvider(KEY, transport=httpx.MockTransport(handle))


def sse(data):
    return httpx.Response(200, headers=HEADERS, content=data.encode())


async def test_visible_text_only():
    data = event() + event("你") + event("好") + event(reason="stop") + DONE
    chunks = provider(sse(data)).stream("test", MESSAGES)
    assert [s async for s in chunks] == ["你", "好"]


@pytest.mark.parametrize(
    ("response", "hint"),
    [
        (httpx.Response(401, text=KEY), "认证"),
        (httpx.Response(429), "频繁"),
        (httpx.Response(400), "缩短"),
        (httpx.ReadTimeout(KEY), "超时"),
        (httpx.ReadError(KEY), "网络"),
        (sse(event("x") + DONE), "中断"),
        (sse(event("x", "stop")), "中断"),
        (sse(event("x", "length") + DONE), "截断"),
        (sse("data: invalid\n\n"), "解析"),
        (sse(event(reason="stop") + DONE), "为空"),
    ],
)
async def test_failures_safe(tmp_path, caplog, response, hint):
    caplog.set_level("INFO")
    with open_db(tmp_path) as db:
        chat = Conversation(Sessions(db), provider(response))
        req = Request("s", "id", "deepseek", "test", "hello")
        events = [e async for e in chat.send(req)]
        assert events[-1].status == "failed"
        assert hint in events[-1].detail
        assert KEY not in str(events) + caplog.text + "".join(db.iterdump())
        assert Sessions(db).history("s")[0].status == "failed"


def test_missing_settings(monkeypatch):
    monkeypatch.setattr("vesper.settings.ApiEndpoint.saved", lambda self: None)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="--model"):
        create_provider("deepseek", "")
    with pytest.raises(ProviderError, match="DEEPSEEK_API_KEY"):
        create_provider("deepseek", "test")


async def test_cancel_closes_stream(tmp_path):
    closed = asyncio.Event()

    class Delayed(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield event("hello").encode()
            await asyncio.sleep(20)

        async def aclose(self):
            closed.set()

    response = httpx.Response(200, headers=HEADERS, stream=Delayed())
    with open_db(tmp_path) as db:
        chat = Conversation(Sessions(db), provider(response))
        stream = chat.send(Request("s", "id", "deepseek", "test", "hello"))
        async with asyncio.timeout(2):
            await anext(stream)
            assert (await anext(stream)).text == "hello"
            chat.cancel("id")
            assert (await anext(stream)).status == "cancelled"
            assert closed.is_set()
