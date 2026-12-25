from collections.abc import AsyncIterator
from typing import Literal, Protocol, TypedDict


class Message(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class ProviderError(Exception):
    """Only safe, user-facing messages may cross the provider boundary."""


class Provider(Protocol):
    def stream(self, model: str, messages: list[Message]) -> AsyncIterator[str]:
        """Yield visible text. Raise ProviderError for an incomplete response."""
        ...
