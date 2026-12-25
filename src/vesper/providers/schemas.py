"""Transport-neutral model inputs and events for one inference call."""

from dataclasses import dataclass

from vesper.core.messages import Message


@dataclass(frozen=True)
class ModelRequest:
    model: str
    messages: list[Message]


@dataclass(frozen=True)
class ModelText:
    text: str


@dataclass(frozen=True)
class ModelCompleted:
    """Only emitted after the provider has confirmed a complete response."""


ModelEvent = ModelText | ModelCompleted
