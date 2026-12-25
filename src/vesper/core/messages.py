"""Shared message shape independent of database rows and provider SDKs."""

from typing import Literal, TypedDict


class Message(TypedDict):
    role: Literal["user", "assistant", "system"]
    content: str
