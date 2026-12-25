import json

import httpx
import pytest

from vesper.providers.base import ProviderError
from vesper.providers.deepseek import DeepSeekProvider
from vesper.providers.schemas import ModelCompleted, ModelRequest, ToolRound
from vesper.tools.base import ToolCall, ToolResult
from vesper.tools.registry import CurrentTime, ToolRegistry


def chunk(delta, reason=None):
    data = {"choices": [{"delta": delta, "finish_reason": reason}]}
    return "data: " + json.dumps(data) + "\n\n"


def tool_stream():
    return (
        chunk(
            {
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "clock",
                        "function": {"name": "get_current_time", "arguments": "{"},
                    }
                ]
            }
        )
        + chunk({"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]}, "tool_calls")
        + "data: [DONE]\n\n"
    )


async def test_tool_protocol():
    call = ToolCall("clock", "get_current_time", "{}")
    tools = ToolRegistry(CurrentTime()).schemas((call.name,))
    messages = [{"role": "user", "content": "time"}]

    def handle(request):
        body = json.loads(request.content)
        assert body["thinking"] == {"type": "disabled"}
        assert body["tools"][0]["function"]["name"] == call.name
        if len(body["messages"]) == 1:
            data = tool_stream()
        else:
            assert body["messages"][-2]["tool_calls"][0]["id"] == "clock"
            assert body["messages"][-1] == {
                "role": "tool",
                "tool_call_id": "clock",
                "content": "now",
            }
            data = chunk({"content": "ok"}, "stop") + "data: [DONE]\n\n"
        return httpx.Response(
            200, headers={"Content-Type": "text/event-stream"}, content=data.encode()
        )

    provider = DeepSeekProvider("test", transport=httpx.MockTransport(handle))
    assert [e async for e in provider.stream_events(ModelRequest("m", messages, tools))] == [
        ModelCompleted((call,))
    ]
    result = ToolRound("", (ToolResult(call, "now"),))
    assert [
        s async for s in provider.stream_text(ModelRequest("m", messages, tools, (result,)))
    ] == ["ok"]
    assert len(messages) == 1


async def test_truncated_tool_call_never_emitted():
    def handle(_):
        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            content=tool_stream().split("data: [DONE]")[0].encode(),
        )

    provider = DeepSeekProvider("test", transport=httpx.MockTransport(handle))
    with pytest.raises(ProviderError, match="中断"):
        await anext(provider.stream_events(ModelRequest("m", [], ({"name": "clock"},))))
