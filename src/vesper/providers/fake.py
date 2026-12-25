import asyncio
from collections.abc import AsyncGenerator

from .base import BaseProvider, ProviderError
from .schemas import ModelCompleted, ModelEvent, ModelRequest, ModelText


class FakeProvider(BaseProvider):
    """Deterministic offline stream with controllable timing and faults."""

    def __init__(self, delay: float = 0.0, *, fail: bool = False):
        self.delay = delay
        self.fail = fail

    async def stream_events(self, request: ModelRequest) -> AsyncGenerator[ModelEvent, None]:
        yield ModelText("收到：")
        for char in request.messages[-1]["content"]:
            await asyncio.sleep(self.delay)
            if self.fail:
                raise ProviderError("模拟连接中断。")
            yield ModelText(char)
        yield ModelCompleted()
