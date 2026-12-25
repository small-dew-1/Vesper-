from collections.abc import AsyncGenerator
from contextlib import aclosing

from vesper.context.base import BaseContextBuilder
from vesper.core.events import Request
from vesper.providers.base import BaseProvider, ProviderError
from vesper.providers.schemas import ModelRequest

from .base import AgentError, AgentText, BaseAgent


class ChatAgent(BaseAgent):
    """Build context once and make one text-only model call per turn."""

    def __init__(self, provider: BaseProvider, context_builder: BaseContextBuilder):
        self.provider = provider
        self.context_builder = context_builder

    async def run(self, request: Request) -> AsyncGenerator[AgentText, None]:
        # Direct v0.1.1 callers may still construct ChatAgent outside of VesperApp.
        messages = (
            request.snapshot.messages() if request.snapshot else self.context_builder.build(request)
        )
        model_input = ModelRequest(request.model, messages)
        try:
            # Forward cancellation through every iterator, including the HTTP stream.
            async with aclosing(self.provider.stream_text(model_input)) as fragments:
                async for text in fragments:
                    if text:
                        yield AgentText(text)
        except ProviderError as exc:
            raise AgentError(str(exc)) from exc
