from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from dataclasses import dataclass

from vesper.core.events import Progress, Request


class AgentError(Exception):
    """Safe failure that may be shown to the client."""


@dataclass(frozen=True)
class AgentText:
    """Visible answer fragment. Only the runtime may finalize a turn."""

    text: str


AgentEvent = AgentText | Progress


class BaseAgent(ABC):
    """An agent may use one model, multiple calls, or an external runtime."""

    @abstractmethod
    def run(self, request: Request) -> AsyncGenerator[AgentEvent, None]:
        """Yield answer fragments and release upstream resources on close."""
