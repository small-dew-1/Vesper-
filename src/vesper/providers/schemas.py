"""Transport-neutral model inputs and events for one inference call."""

from dataclasses import dataclass

from vesper.core.messages import Message
from vesper.tools.base import ToolCall, ToolResult


@dataclass(frozen=True)
class ToolRound:
    text: str
    results: tuple[ToolResult, ...]


@dataclass(frozen=True)
class ModelCapabilities:
    history_turns: int = 10
    tool_calling: bool = False


@dataclass(frozen=True)
class ModelRequest:
    model: str
    messages: list[Message]
    tools: tuple[dict, ...] = ()
    rounds: tuple[ToolRound, ...] = ()


@dataclass(frozen=True)
class ModelText:
    text: str


@dataclass(frozen=True)
class ModelCompleted:
    """Only emitted after the provider has confirmed a complete response."""

    calls: tuple[ToolCall, ...] = ()


ModelEvent = ModelText | ModelCompleted
