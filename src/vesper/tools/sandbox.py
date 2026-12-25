"""No host fallback. A command backend must supply real isolation before enabling it."""

from abc import ABC, abstractmethod

from .base import ToolError


class BaseSandbox(ABC):
    @abstractmethod
    async def execute(self, argv: tuple[str, ...]) -> str:
        """Execute an argument vector in an isolated, resource-limited workspace."""


class DisabledSandbox(BaseSandbox):
    async def execute(self, argv: tuple[str, ...]) -> str:
        raise ToolError("尚未配置沙箱，拒绝执行命令。")
