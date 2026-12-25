"""Bounded tool loop. Only complete, validated model responses can start tools."""

import json
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import asdict

from vesper.core.events import CheckpointSaved, Request, ToolFinished, ToolStarted
from vesper.providers.base import BaseProvider, ProviderError
from vesper.providers.schemas import ModelCompleted, ModelRequest, ModelText, ToolRound
from vesper.tools.base import ToolCall, ToolError, ToolResult
from vesper.tools.executor import ToolExecutor

from .base import AgentError, AgentEvent, AgentText, BaseAgent


def restore_rounds(payload: str | None) -> list[ToolRound]:
    if payload is None:
        return []
    state = json.loads(payload)
    if state["version"] != 1:
        raise AgentError("检查点版本不兼容。")
    return [
        ToolRound(
            batch["text"],
            tuple(
                ToolResult(ToolCall(**result["call"]), result["content"])
                for result in batch["results"]
            ),
        )
        for batch in state["rounds"]
    ]


class ToolCallingAgent(BaseAgent):
    def __init__(self, provider: BaseProvider, executor: ToolExecutor, max_steps: int):
        self.provider = provider
        self.executor = executor
        self.max_steps = max_steps

    async def run(self, request: Request) -> AsyncGenerator[AgentEvent, None]:
        if request.snapshot is None:
            raise AgentError("工具执行需要统一上下文。")
        rounds = restore_rounds(request.resume_payload)
        seen = {result.call.call_id for batch in rounds for result in batch.results}
        try:
            schemas = self.executor.schemas()
            allowed = {schema["name"] for schema in schemas}
            if any(result.call.name not in allowed for batch in rounds for result in batch.results):
                raise AgentError("检查点包含当前未授权的工具，无法恢复。")
            for step in range(len(rounds) + 1, self.max_steps + 1):
                model_input = ModelRequest(
                    request.model, request.snapshot.messages(), schemas, tuple(rounds)
                )
                text = []
                end = None
                async with aclosing(self.provider.stream_events(model_input)) as stream:
                    async for event in stream:
                        if end is not None:
                            raise AgentError("模型重复返回结束事件。")
                        if isinstance(event, ModelText):
                            text.append(event.text)
                            yield AgentText(event.text)
                        elif isinstance(event, ModelCompleted):
                            end = event
                        else:
                            raise AgentError("无法识别模型事件。")
                if end is None:
                    raise AgentError("模型输出意外中断。")
                if not end.calls:
                    if not "".join(text).strip():
                        raise AgentError("模型返回空消息。")
                    return
                if step == self.max_steps or len(end.calls) > 8:
                    raise AgentError("超过工具执行预算。")
                ids = {c.call_id for c in end.calls}
                if not all(ids) or ids & seen or len(ids) != len(end.calls):
                    raise AgentError("工具调用 ID 缺失或重复。")
                seen.update(ids)
                results = []
                for call in end.calls:
                    yield ToolStarted(call.call_id, call.name)
                    result = await self.executor.execute(call)
                    results.append(result)
                    yield ToolFinished(call.call_id, call.name)
                rounds.append(ToolRound("".join(text), tuple(results)))
                # Only replay complete call/result groups. Never retry a half-executed batch.
                payload = json.dumps(
                    {"version": 1, "rounds": [asdict(r) for r in rounds]}, ensure_ascii=False
                )
                yield CheckpointSaved(step, payload)
            raise AgentError("超过工具执行预算。")
        except (ProviderError, ToolError) as exc:
            raise AgentError(str(exc)) from exc
