import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass

from vesper.providers.base import Message, Provider, ProviderError
from vesper.storage.sessions import Sessions

from .events import Event, Finished, Request, Started, TextDelta

logger = logging.getLogger(__name__)
RENEW_SECONDS = 10


@dataclass
class _Run:
    task: asyncio.Task | None = None
    cancelled: bool = False


class Conversation:
    """One instance per client event loop. All methods run on that loop."""

    def __init__(self, sessions: Sessions, provider: Provider):
        self.sessions = sessions
        self.provider = provider
        self._active: dict[str, _Run] = {}

    def cancel(self, run_id: str) -> None:
        run = self._active.get(run_id)
        if run is not None and not run.cancelled:
            run.cancelled = True
            if run.task:
                run.task.cancel()

    async def _produce(
        self, model: str, messages: list[Message], queue: asyncio.Queue[str | Finished]
    ) -> None:
        try:
            async with aclosing(self.provider.stream(model, messages)) as stream:
                async for text in stream:
                    if text:
                        await queue.put(text)
            outcome = Finished("completed")
        except ProviderError as exc:
            outcome = Finished("failed", str(exc))
        except Exception as exc:  # noqa: BLE001 - never expose raw provider errors to clients
            logger.warning("provider_error=%s", type(exc).__name__)
            outcome = Finished("failed", "模型连接异常，请稍后重试。")
        await queue.put(outcome)

    async def send(self, request: Request) -> AsyncIterator[Event]:
        messages = self.sessions.begin(request)
        key = request.request_id
        run = self._active[key] = _Run()
        queue: asyncio.Queue[str | Finished] = asyncio.Queue(maxsize=64)
        parts: list[str] = []
        result = Finished("cancelled", "已停止生成。")
        started = time.monotonic()
        renew_at = started + RENEW_SECONDS
        try:
            yield Started(key)
            if not run.cancelled:
                run.task = asyncio.create_task(self._produce(request.model, messages, queue))
            while not run.cancelled:
                if time.monotonic() >= renew_at:
                    if not self.sessions.renew(key):
                        result = Finished("interrupted", "会话已由其他进程接管。")
                        break
                    renew_at = time.monotonic() + RENEW_SECONDS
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
                parts.append(item)
                yield TextDelta(item)
        finally:
            self._active.pop(key, None)
            if run.task:
                if not run.task.done() and not run.task.cancelling():
                    run.task.cancel()
                await asyncio.gather(run.task, return_exceptions=True)
            saved = self.sessions.finish(key, result.status, "".join(parts))
            if not saved:
                result = Finished("interrupted", "当前轮次已过期，请重新加载会话。")
            logger.info(
                "run=%s status=%s elapsed=%.2f", key, result.status, time.monotonic() - started
            )
        yield result
