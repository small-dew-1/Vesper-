import asyncio
from collections.abc import AsyncIterator

from .base import Message, ProviderError


class FakeProvider:
    """Deterministic offline stream with controllable timing and faults."""

    def __init__(self, delay: float = 0.0, *, fail: bool = False):
        self.delay = delay
        self.fail = fail

    async def stream(self, model: str, messages: list[Message]) -> AsyncIterator[str]:
        yield "收到："
        for char in messages[-1]["content"]:
            await asyncio.sleep(self.delay)
            if self.fail:
                raise ProviderError("模拟连接中断。")
            yield char
