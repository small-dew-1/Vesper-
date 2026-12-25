import json
from collections.abc import AsyncGenerator
from contextlib import aclosing

from vesper.codex import client
from vesper.core.events import Request
from vesper.providers.base import ProviderError

from .base import AgentError, AgentText, BaseAgent


class CodexAgent(BaseAgent):
    """Use Vesper's context snapshot, never a persistent Codex thread."""

    async def run(self, request: Request) -> AsyncGenerator[AgentText, None]:
        history = request.snapshot.messages()[:-1] if request.snapshot else []
        prompt = json.dumps({"history": history, "current": request.text}, ensure_ascii=False)
        try:
            client.ensure_enabled()
            async with client.session(isolated=True) as rpc:
                await client.require_chatgpt(rpc)
                thread = await client.start_thread(rpc, request.model)
                async with aclosing(client.answer(rpc, thread, prompt)) as stream:
                    async for text in stream:
                        yield AgentText(text)
        except ProviderError as exc:
            raise AgentError(str(exc)) from None
