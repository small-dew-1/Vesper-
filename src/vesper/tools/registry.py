from datetime import datetime

from .base import BaseTool, ToolError


class CurrentTime(BaseTool):
    name = "get_current_time"
    description = "Return local date and time including UTC offset."

    async def execute(self, args: dict) -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")


class ToolRegistry:
    def __init__(self, *tools: BaseTool):
        self._tools: dict[str, BaseTool] = {}
        for tool in tools:
            self.register(tool)

    def register(self, tool: BaseTool) -> None:
        if not tool.name or tool.name in self._tools:
            raise ValueError("Invalid or duplicate tool")
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool:
        if name not in self._tools:
            raise ToolError("工具未注册。")
        return self._tools[name]

    def schemas(self, names: tuple[str, ...]) -> tuple[dict, ...]:
        return tuple(
            {"name": t.name, "description": t.description, "parameters": t.parameters}
            for t in (self.get(name) for name in names)
        )
