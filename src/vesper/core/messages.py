"""Shared message shape independent of database rows and provider SDKs."""

from dataclasses import dataclass
from typing import Literal, TypedDict

Role = Literal["user", "assistant", "system"]


class Message(TypedDict):
    role: Role
    content: str


@dataclass(frozen=True)
class ContextSnapshot:
    entries: tuple[tuple[Role, str], ...]

    def messages(self) -> list[Message]:
        # Each adapter receives a copy so protocol-specific edits cannot change history.
        return [Message(role=role, content=text) for role, text in self.entries]
