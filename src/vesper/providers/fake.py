import asyncio
from collections.abc import AsyncGenerator

from vesper.tools.base import ToolCall

from .base import BaseProvider, ProviderError
from .schemas import ModelCapabilities, ModelCompleted, ModelEvent, ModelRequest, ModelText


class FakeProvider(BaseProvider):
    """Deterministic offline stream with controllable timing and faults."""

    capabilities = ModelCapabilities(tool_calling=True)

    def __init__(self, delay: float = 0.0, *, fail: bool = False):
        self.delay = delay
        self.fail = fail

    async def stream_events(self, request: ModelRequest) -> AsyncGenerator[ModelEvent, None]:
        if request.rounds:
            yield ModelText("当前时间：" + request.rounds[-1].results[0].content)
            yield ModelCompleted()
            return
        text = request.messages[-1]["content"]
        if any(t["name"] == "get_current_time" for t in request.tools) and any(
            word in text.lower() for word in ("时间", "几点", "time")
        ):
            yield ModelCompleted((ToolCall("clock", "get_current_time", "{}"),))
            return
        yield ModelText("收到：")
        for char in text:
            await asyncio.sleep(self.delay)
            if self.fail:
                raise ProviderError("模拟连接中断。")
            yield ModelText(char)
        yield ModelCompleted()
