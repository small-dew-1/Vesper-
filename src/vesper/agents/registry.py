"""Named agent settings are independent of the connection selected by the user."""

from collections.abc import Callable
from dataclasses import dataclass

from vesper.context.base import BaseContextBuilder
from vesper.providers.base import BaseProvider, ProviderError

from .base import BaseAgent
from .chat import ChatAgent


@dataclass(frozen=True)
class AgentDefinition:
    name: str
    system_prompt: str = ""
    tools: tuple[str, ...] = ()
    max_steps: int = 6


AgentFactory = Callable[[BaseProvider, BaseContextBuilder, AgentDefinition], BaseAgent]


class AgentRegistry:
    def __init__(self):
        self._entries: dict[str, tuple[AgentDefinition, AgentFactory]] = {}
        self.register(
            AgentDefinition("chat"), lambda provider, context, _: ChatAgent(provider, context)
        )

    def register(self, definition: AgentDefinition, factory: AgentFactory) -> None:
        if (
            not definition.name.strip()
            or definition.name in self._entries
            or definition.max_steps < 1
        ):
            raise ValueError("Invalid or duplicate agent definition")
        self._entries[definition.name] = (definition, factory)

    def resolve(self, name: str) -> tuple[AgentDefinition, AgentFactory]:
        if name not in self._entries:
            raise ProviderError("找不到指定的 Agent。")
        return self._entries[name]

    def names(self) -> tuple[str, ...]:
        return tuple(self._entries)
