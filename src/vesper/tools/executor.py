import asyncio
import json
from dataclasses import dataclass

from .base import ToolCall, ToolError, ToolResult
from .registry import ToolRegistry
from .sandbox import BaseSandbox, DisabledSandbox


@dataclass(frozen=True)
class PermissionPolicy:
    tools: tuple[str, ...] = ()
    commands: bool = False


class ToolExecutor:
    def __init__(
        self,
        registry: ToolRegistry,
        policy: PermissionPolicy,
        *,
        sandbox: BaseSandbox | None = None,
    ):
        self.registry = registry
        self.policy = policy
        self.sandbox = sandbox or DisabledSandbox()

    def schemas(self) -> tuple[dict, ...]:
        return self.registry.schemas(self.policy.tools)

    async def run_command(self, argv: tuple[str, ...]) -> str:
        if not self.policy.commands:
            raise ToolError("当前权限不允许执行命令。")
        return await self.sandbox.execute(argv)

    async def execute(self, call: ToolCall) -> ToolResult:
        # Recheck the allowlist here: a provider can invent calls absent from its schemas.
        if call.name not in self.policy.tools:
            raise ToolError("当前 Agent 无权调用该工具。")
        tool = self.registry.get(call.name)
        try:
            args = json.loads(call.arguments)
        except (ValueError, TypeError, RecursionError):
            raise ToolError("无法解析工具参数。") from None
        if not isinstance(args, dict):
            raise ToolError("工具参数必须是对象。")
        tool.validate(args)
        try:
            async with asyncio.timeout(10):
                result = await tool.execute(args)
        except TimeoutError:
            raise ToolError("工具执行超时。") from None
        if not isinstance(result, str) or len(result) > 32000:
            raise ToolError("工具结果不符合要求。")
        return ToolResult(call, result)
