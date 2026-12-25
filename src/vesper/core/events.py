from dataclasses import dataclass, field
from typing import Literal

from .messages import ContextSnapshot

Status = Literal["completed", "cancelled", "failed", "interrupted"]


@dataclass(frozen=True)
class Request:
    session_id: str
    request_id: str
    provider: str
    model: str
    text: str
    agent: str = "chat"
    resume_from: str | None = None
    snapshot: ContextSnapshot | None = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class Started:
    run_id: str


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class Finished:
    status: Status
    detail: str = ""


Event = Started | TextDelta | Finished
