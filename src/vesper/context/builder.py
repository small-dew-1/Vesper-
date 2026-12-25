from vesper.core.events import Request
from vesper.core.messages import Message
from vesper.core.repository import HistoryReader

from .base import BaseContextBuilder


class SlidingWindowContextBuilder(BaseContextBuilder):
    """Count complete turns, never individual messages or partial replies."""

    def __init__(self, history: HistoryReader, max_turns: int = 10):
        if max_turns < 0:
            raise ValueError("max_turns must be non-negative")
        self.history = history
        self.max_turns = max_turns

    def build(self, request: Request) -> list[Message]:
        history = self.history.recent_completed(request.session_id, self.max_turns)
        return [*history, Message(role="user", content=request.text)]
