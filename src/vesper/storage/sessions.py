"""Compatibility for callers using the combined v0.1.0 begin() method."""

from vesper.context.builder import SlidingWindowContextBuilder
from vesper.core.events import Request
from vesper.core.messages import Message
from vesper.core.repository import Session, Transcript

from .sqlite_sessions import SQLiteSessionRepository

__all__ = ["Session", "Sessions", "Transcript"]


class Sessions(SQLiteSessionRepository):
    def begin(self, request: Request) -> list[Message]:
        self.start_turn(request)
        return SlidingWindowContextBuilder(self).build(request)
