"""Contracts used by the runtime and clients. No SQLite or model dependencies."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol

from .events import Progress, Request, Status
from .messages import Message


class StorageError(Exception):
    """A safe message to show in either client."""


@dataclass(frozen=True)
class Session:
    id: str
    provider: str
    model: str
    title: str
    updated_at: float


@dataclass(frozen=True)
class Transcript:
    text: str
    reply: str
    status: str


class HistoryReader(Protocol):
    def recent_completed(self, session_id: str, limit: int) -> list[Message]:
        """Return at most limit successful turns, oldest first."""
        ...


class RunJournal(Protocol):
    def record(self, run_id: str, event: Progress) -> None: ...
    def latest(self, session_id: str) -> Request: ...
    def begin_child(self, parent: str, child: str, agent: str) -> tuple[str, str]: ...
    def finish_child(self, parent: str, child: str, status: str) -> None: ...


class SessionRepository(ABC):
    """One turn reserves its session until finish or lease expiry."""

    journal: RunJournal | None = None

    def switch_model(
        self, session_id: str, expected: tuple[str, str], target: tuple[str, str]
    ) -> None:
        """Change the current selection only if the caller still owns the displayed view."""
        raise StorageError("当前存储不支持切换模型。")

    @abstractmethod
    def get(self, session_id: str) -> Session: ...

    @abstractmethod
    def list_sessions(self) -> list[Session]: ...

    @abstractmethod
    def history(self, session_id: str) -> list[Transcript]: ...

    @abstractmethod
    def recent_completed(self, session_id: str, limit: int) -> list[Message]: ...

    @abstractmethod
    def start_turn(self, request: Request) -> None:
        """Atomically claim the lease and save the user input."""

    @abstractmethod
    def renew(self, run_id: str) -> bool:
        """Return False if the writer no longer owns the lease."""

    @abstractmethod
    def finish(self, run_id: str, status: Status, reply: str) -> bool:
        """Commit the reply and final state together, only for the active writer."""
