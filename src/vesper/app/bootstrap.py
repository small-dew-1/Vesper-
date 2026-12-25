"""Composition root. Concrete providers, repository and strategies meet here."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from vesper.agents.base import BaseAgent
from vesper.agents.chat import ChatAgent
from vesper.context.builder import SlidingWindowContextBuilder
from vesper.core.repository import SessionRepository
from vesper.core.runtime import ConversationRuntime
from vesper.providers.base import ProviderError
from vesper.providers.registry import PROVIDERS, ProviderSpec
from vesper.storage.db import open_db
from vesper.storage.sqlite_sessions import SQLiteSessionRepository


@dataclass(frozen=True)
class Backend:
    label: str
    build_agent: Callable[[SessionRepository, str], BaseAgent]
    fixed_model: str | None = None

    def select_model(self, model: str | None) -> str:
        if self.fixed_model is not None:
            if model:
                raise ProviderError("该后端使用固定模型，请移除 --model。")
            return self.fixed_model
        return (model or "").strip()


def chat_backend(spec: ProviderSpec) -> Backend:
    def build(sessions: SessionRepository, model: str) -> ChatAgent:
        return ChatAgent(spec.factory(model), SlidingWindowContextBuilder(sessions))

    return Backend(spec.label, build, spec.fixed_model)


# A future external runtime can register its own build_agent without a text provider.
BACKENDS = {name: chat_backend(spec) for name, spec in PROVIDERS.items()}


@dataclass(frozen=True)
class VesperApp:
    sessions: SessionRepository
    backends: Mapping[str, Backend]

    def connect(self, name: str, model: str) -> ConversationRuntime:
        backend = self.backends.get(name)
        if backend is None:
            raise ProviderError("当前版本不支持该后端，请升级 Vesper。")
        agent = backend.build_agent(self.sessions, model)
        return ConversationRuntime(self.sessions, agent, target=(name, model))


@contextmanager
def open_app(home: Path | None = None) -> Iterator[VesperApp]:
    with open_db(home) as db:
        yield VesperApp(SQLiteSessionRepository(db), BACKENDS)
