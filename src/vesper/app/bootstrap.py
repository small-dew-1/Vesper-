"""Composition root. Concrete providers, repository and strategies meet here."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from vesper.agents.base import BaseAgent
from vesper.agents.registry import AgentRegistry
from vesper.context.manager import ContextManager
from vesper.core.repository import SessionRepository
from vesper.core.runtime import ConversationRuntime
from vesper.providers.base import ProviderError
from vesper.providers.registry import PROVIDERS, ProviderSpec
from vesper.providers.schemas import ModelCapabilities
from vesper.storage.db import open_db
from vesper.storage.sqlite_sessions import SQLiteSessionRepository


@dataclass(frozen=True)
class Backend:
    label: str
    build_agent: Callable[[SessionRepository, str], BaseAgent] | None = None
    fixed_model: str | None = None
    provider: ProviderSpec | None = None

    def select_model(self, model: str | None) -> str:
        if self.fixed_model is not None:
            if model:
                raise ProviderError("该后端使用固定模型，请移除 --model。")
            return self.fixed_model
        return (model or "").strip()


# A future external runtime can register its own build_agent without a text provider.
BACKENDS = {
    name: Backend(spec.label, fixed_model=spec.fixed_model, provider=spec)
    for name, spec in PROVIDERS.items()
}


@dataclass(frozen=True)
class VesperApp:
    sessions: SessionRepository
    backends: Mapping[str, Backend]
    agents: AgentRegistry = field(default_factory=AgentRegistry)

    def switch_model(
        self,
        session_id: str,
        current: tuple[str, str],
        name: str,
        model: str | None,
        *,
        confirmed: bool = False,
        agent_name: str = "chat",
    ) -> ConversationRuntime:
        backend = self.backends.get(name)
        if backend is None:
            raise ProviderError("未知后端，请使用 /model 查看可用选项。")
        if current[0] != name and not confirmed:
            raise ProviderError("跨后端切换需要先确认发送历史的范围。")
        selected = backend.select_model(model)
        runtime = self.connect(name, selected, agent_name)
        self.sessions.switch_model(session_id, current, (name, selected))
        return runtime

    def connect(self, name: str, model: str, agent_name: str = "chat") -> ConversationRuntime:
        backend = self.backends.get(name)
        if backend is None:
            raise ProviderError("当前版本不支持该后端，请升级 Vesper。")
        definition, factory = self.agents.resolve(agent_name)
        if backend.provider:
            provider = backend.provider.factory(model)
            if definition.tools and not provider.capabilities.tool_calling:
                raise ProviderError("当前模型不支持工具调用。")
            context = ContextManager(self.sessions, provider.capabilities, definition.system_prompt)
            agent = factory(provider, context.builder, definition)
        elif backend.build_agent and agent_name == "chat":
            context = ContextManager(self.sessions, ModelCapabilities())
            agent = backend.build_agent(self.sessions, model)
        else:
            raise ProviderError("当前后端不支持该 Agent。")
        return ConversationRuntime(
            self.sessions, agent, target=(name, model), context=context, agent_name=agent_name
        )


@contextmanager
def open_app(home: Path | None = None) -> Iterator[VesperApp]:
    with open_db(home) as db:
        yield VesperApp(SQLiteSessionRepository(db), BACKENDS)
