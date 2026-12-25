"""Build one immutable snapshot per run, regardless of the selected backend."""

from dataclasses import replace

from vesper.core.events import Request
from vesper.core.messages import ContextSnapshot
from vesper.core.repository import HistoryReader
from vesper.providers.schemas import ModelCapabilities

from .builder import SlidingWindowContextBuilder


class ContextManager:
    def __init__(
        self,
        history: HistoryReader,
        capabilities: ModelCapabilities,
        system_prompt: str = "",
        max_turns: int = 10,
    ):
        self.builder = SlidingWindowContextBuilder(
            history, min(max_turns, capabilities.history_turns)
        )
        self.system_prompt = system_prompt

    def prepare(self, request: Request, *, isolated: bool = False) -> Request:
        # A delegated task gets its own system prompt and instruction, never the root history.
        messages = (
            [{"role": "user", "content": request.text}] if isolated else self.builder.build(request)
        )
        if self.system_prompt:
            messages.insert(0, {"role": "system", "content": self.system_prompt})
        snapshot = ContextSnapshot(tuple((m["role"], m["content"]) for m in messages))
        return replace(request, snapshot=snapshot)
