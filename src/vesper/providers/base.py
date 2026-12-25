from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from contextlib import aclosing

from vesper.core.messages import Message

from .schemas import ModelCapabilities, ModelCompleted, ModelEvent, ModelRequest, ModelText


class ProviderError(Exception):
    """Only safe, user-facing messages may cross the provider boundary."""


class BaseProvider(ABC):
    """One model call. Adapters own transport details, never conversation state."""

    capabilities = ModelCapabilities()

    @abstractmethod
    def stream_events(self, request: ModelRequest) -> AsyncGenerator[ModelEvent, None]:
        """Yield normalized events, ending with exactly one ModelCompleted."""

    async def stream_text(self, request: ModelRequest) -> AsyncGenerator[str, None]:
        # A silent EOF or an unsupported event must not commit a partial answer.
        completed = False
        async with aclosing(self.stream_events(request)) as events:
            async for event in events:
                if completed:
                    raise ProviderError("模型响应结束后仍收到数据。")
                if isinstance(event, ModelCompleted):
                    if event.calls:
                        raise ProviderError("普通对话不能执行工具。")
                    completed = True
                elif isinstance(event, ModelText):
                    yield event.text
                else:
                    raise ProviderError("当前对话不支持该模型事件。")
        if not completed:
            raise ProviderError("模型响应意外中断，请重试。")

    def stream(self, model: str, messages: list[Message]) -> AsyncGenerator[str, None]:
        """Compatibility entry point for v0.1.0 text-only callers."""
        return self.stream_text(ModelRequest(model, messages))


Provider = BaseProvider
