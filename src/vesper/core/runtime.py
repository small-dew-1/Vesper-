import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass, replace

from vesper.agents.base import AgentError, AgentText, BaseAgent
from vesper.context.manager import ContextManager

from .events import CheckpointSaved, Event, Finished, Progress, Request, Started, TextDelta
from .repository import SessionRepository, StorageError

logger = logging.getLogger(__name__)
RENEW_SECONDS = 10


@dataclass
class _Run:
    task: asyncio.Task | None = None
    cancelled: bool = False


class ConversationRuntime:
    """One instance per client event loop. All methods run on that loop."""

    def __init__(
        self,
        sessions: SessionRepository,
        agent: BaseAgent,
        *,
        target: tuple[str, str] | None = None,
        context: ContextManager | None = None,
        agent_name: str = "chat",
        renew_seconds: float = RENEW_SECONDS,
    ):
        self.sessions = sessions
        self.agent = agent
        self.target = target
        self.context = context
        self.agent_name = agent_name
        self.renew_seconds = renew_seconds
        self._active: dict[str, _Run] = {}

    def cancel(self, run_id: str) -> None:
        run = self._active.get(run_id)
        if run is not None and not run.cancelled:
            run.cancelled = True
            if run.task:
                run.task.cancel()

    async def _produce(
        self, request: Request, queue: asyncio.Queue[str | Progress | Finished]
    ) -> None:
        try:
            if self.context is not None:
                request = self.context.prepare(request)
            async with aclosing(self.agent.run(request)) as stream:
                async for fragment in stream:
                    if isinstance(fragment, AgentText):
                        await queue.put(fragment.text)
                    else:
                        journal = self.sessions.journal
                        if journal is None:
                            raise AgentError("当前存储不支持工具执行记录。")
                        # Persist before advancing the generator to the next effect.
                        journal.record(request.request_id, fragment)
                        if isinstance(fragment, CheckpointSaved):
                            fragment = replace(fragment, payload=None)
                        await queue.put(fragment)
            outcome = Finished("completed")
        except (AgentError, StorageError) as exc:
            outcome = Finished("failed", str(exc))
        except Exception as exc:  # noqa: BLE001 - agent errors can contain credentials
            logger.warning("agent_error=%s", type(exc).__name__)
            outcome = Finished("failed", "本轮执行异常，请稍后重试。")
        await queue.put(outcome)

    async def send(self, request: Request) -> AsyncGenerator[Event, None]:
        # Clients may switch models while reusing a window. Check the connection
        # before allowing a stale request to load history from a different session.
        if self.target is not None and (request.provider, request.model) != self.target:
            raise StorageError("请求与当前模型连接不匹配，请重新连接。")
        # Reserve the turn first. Context construction runs inside the protected task
        # so a failed lookup also gets a terminal state and releases the lease.
        request = replace(request, agent=self.agent_name)
        self.sessions.start_turn(request)
        key = request.request_id
        run = self._active[key] = _Run()
        queue: asyncio.Queue[str | Progress | Finished] = asyncio.Queue(maxsize=64)
        parts: list[str] = []
        result = Finished("cancelled", "已停止生成。")
        started = time.monotonic()
        renew_at = started + self.renew_seconds
        try:
            yield Started(key)
            if not run.cancelled:
                run.task = asyncio.create_task(self._produce(request, queue))
            while not run.cancelled:
                if time.monotonic() >= renew_at:
                    if not self.sessions.renew(key):
                        result = Finished("interrupted", "会话已由其他进程接管。")
                        break
                    renew_at = time.monotonic() + self.renew_seconds
                try:
                    # Bounded wait keeps Windows console interrupts responsive.
                    item = await asyncio.wait_for(queue.get(), timeout=0.1)
                except TimeoutError:
                    if run.task and run.task.done() and queue.empty() and not run.cancelled:
                        result = Finished("failed", "响应意外结束。")
                        break
                    continue
                if run.cancelled:
                    break
                if isinstance(item, Finished):
                    result = item
                    break
                if isinstance(item, str):
                    parts.append(item)
                    yield TextDelta(item)
                else:
                    yield item
        finally:
            self._active.pop(key, None)
            if run.task:
                if not run.task.done() and not run.task.cancelling():
                    run.task.cancel()
                await asyncio.gather(run.task, return_exceptions=True)
            # Only the writer that still owns the lease may report success.
            saved = self.sessions.finish(key, result.status, "".join(parts))
            if not saved:
                result = Finished("interrupted", "当前轮次已过期，请重新加载会话。")
            logger.info(
                "run=%s status=%s elapsed=%.2f", key, result.status, time.monotonic() - started
            )
        yield result
