from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar


class ToolError(Exception):
    """Safe validation, policy or execution failure."""


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ToolResult:
    call: ToolCall
    content: str


class BaseTool(ABC):
    """Only trusted, in-process implementations may be registered."""

    name: str
    description: str
    parameters: ClassVar[dict] = {"type": "object", "properties": {}, "additionalProperties": False}

    def validate(self, args: dict) -> None:
        if args:
            raise ToolError("该工具不接受参数。")

    @abstractmethod
    async def execute(self, args: dict) -> str:
        """Run a validated read-only operation. Commands use the sandbox interface."""
