"""Run one asynchronous operation per worker. Only the GUI thread touches widgets."""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import aclosing, suppress
from dataclasses import dataclass, replace
from threading import Event

from PySide6.QtCore import QObject, QThread, Signal, Slot

from vesper.app.bootstrap import open_app
from vesper.app.connections import diagnose
from vesper.core.events import Request
from vesper.core.repository import Session, StorageError, Transcript
from vesper.providers.base import ProviderError

Publish = Callable[[object], None]
Operation = Callable[[Publish], Awaitable[object]]


class Job(QThread):
    progress = Signal(object)

    def __init__(
        self, parent: QObject, operation: Operation, done: Callable, progress: Publish | None = None
    ):
        super().__init__(parent)
        self.operation = operation
        self.done = done
        self.result = None
        self.error = ""
        self.stopping = Event()
        self.task: asyncio.Task | None = None
        self.on_progress = progress
        # This QObject lives on the GUI thread even though run() does not.
        self.progress.connect(self._deliver)
        self.finished.connect(self._finish)

    @Slot(object)
    def _deliver(self, value):
        if self.on_progress and not self.stopping.is_set():
            self.on_progress(value)

    @Slot()
    def _finish(self):
        self.done(self.result, self.error)
        self.deleteLater()

    def cancel(self):
        if self.stopping.is_set():
            return
        self.stopping.set()
        task = self.task
        if task:
            try:
                task.get_loop().call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass  # The operation finished while its event loop was closing.

    async def _execute(self):
        self.task = asyncio.current_task()
        if not self.stopping.is_set():
            self.result = await self.operation(self.progress.emit)

    def run(self):
        try:
            asyncio.run(self._execute())
        except asyncio.CancelledError:
            pass
        except (StorageError, ProviderError) as exc:
            self.error = str(exc)
        except (OSError, sqlite3.Error):
            self.error = "无法读写本地数据，请检查目录权限或数据库占用。"
        except Exception as exc:  # noqa: BLE001 - never log provider payloads or credentials
            logging.getLogger(__name__).warning("desktop_job_error=%s", type(exc).__name__)
            self.error = "操作失败，请检查连接后重试。"
        finally:
            self.task = None
            self.operation = None  # Release short-lived closures such as a key input.


@dataclass
class Page:
    sessions: list[Session]
    history: list[Transcript]
    readonly: str = ""
    checkpoint: Request | None = None


async def read_page(sid: str, publish: Publish, *, check_login: bool = False) -> Page:
    with open_app() as app:
        sessions = app.sessions.list_sessions()
        page = Page(sessions, app.sessions.history(sid))
        selected = next((s for s in sessions if s.id == sid), None)
        if selected:
            try:
                app.connect(selected.provider, selected.model)
                if check_login and selected.provider == "codex":
                    await diagnose("codex")
            except ProviderError as exc:
                page.readonly = str(exc)
            if app.sessions.journal and page.history and page.history[-1].status != "completed":
                with suppress(StorageError):
                    # Only send a reference to Qt. Keep tool payloads in the worker.
                    page.checkpoint = replace(app.sessions.journal.latest(sid), resume_payload=None)
        return page


async def converse(request: Request, publish: Publish):
    # Create and release the SQLite connection on the same thread as the stream.
    with open_app() as app:
        if request.resume_from:
            runtime, latest = app.resume_run(request.session_id)
            if (latest.resume_from, latest.provider, latest.model, latest.agent) != (
                request.resume_from,
                request.provider,
                request.model,
                request.agent,
            ):
                raise StorageError("检查点已变化，请刷新会话。")
            request = replace(latest, request_id=request.request_id)
        else:
            runtime = app.connect(request.provider, request.model, request.agent)
        async with aclosing(runtime.send(request)) as stream:
            async for event in stream:
                publish(event)
