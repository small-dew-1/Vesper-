from collections.abc import AsyncGenerator
from typing import Literal, Protocol, TypedDict


class Message(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class ProviderError(Exception):
    """Only safe, user-facing messages may cross the provider boundary."""


class Provider(Protocol):
    def stream(self, model: str, messages: list[Message]) -> AsyncGenerator[str, None]:
        """Yield visible text. Raise ProviderError for an incomplete response."""
        ...
