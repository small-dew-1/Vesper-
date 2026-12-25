import json
from collections.abc import AsyncGenerator

import httpx
from httpx_sse import SSEError, aconnect_sse

from vesper.settings import ApiEndpoint

from .base import BaseProvider, ProviderError
from .errors import http_error
from .schemas import ModelCompleted, ModelEvent, ModelRequest, ModelText
from .tool_protocol import ToolFragments, build_body


class CompletionsProvider(BaseProvider):
    """Shared Chat Completions transport. Vendor-specific tools require opt-in."""

    def __init__(
        self, endpoint: ApiEndpoint, key: str, *, transport: httpx.AsyncBaseTransport | None = None
    ):
        self.endpoint = endpoint
        self._key = key
        self._transport = transport

    async def models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=15) as client:
                result = await client.get(
                    self.endpoint.url + "/models", headers={"Authorization": f"Bearer {self._key}"}
                )
                if not result.is_success:
                    raise ProviderError(http_error(result.status_code))
                names = {row["id"] for row in result.json()["data"]}
                if not names or not all(
                    isinstance(n, str) and n.isprintable() and n.strip() for n in names
                ):
                    raise ValueError
                return sorted(names)
        except httpx.TimeoutException:
            raise ProviderError("获取模型列表超时。") from None
        except httpx.HTTPError:
            raise ProviderError("无法连接模型服务。") from None
        except (ValueError, KeyError, TypeError):
            raise ProviderError("无法解析模型列表。") from None

    async def stream_events(self, request: ModelRequest) -> AsyncGenerator[ModelEvent, None]:
        if request.tools and not self.capabilities.tool_calling:
            raise ProviderError("当前连接不支持工具调用。")
        # One client per turn keeps credentials and stream lifetime bound to this request.
        headers = {"Authorization": f"Bearer {self._key}"}
        body = build_body(request)
        timeout = httpx.Timeout(90.0, connect=15.0)
        stopped = visible = False
        fragments = ToolFragments()
        calls = ()
        try:
            async with (
                httpx.AsyncClient(transport=self._transport, timeout=timeout) as client,
                aconnect_sse(
                    client,
                    "POST",
                    self.endpoint.url + "/chat/completions",
                    headers=headers,
                    json=body,
                ) as source,
            ):
                if not source.response.is_success:
                    raise ProviderError(http_error(source.response.status_code))
                async for event in source.aiter_sse():
                    if event.data == "[DONE]":
                        if stopped and (visible or calls):
                            yield ModelCompleted(calls)
                            return
                        break
                    chunk = json.loads(event.data)
                    choice = chunk["choices"][0]
                    delta = choice.get("delta", {})
                    text = delta.get("content")
                    if stopped or (text is not None and not isinstance(text, str)):
                        raise ValueError("unexpected chunk")
                    if delta.get("tool_calls"):
                        if not request.tools:
                            raise ProviderError("普通对话不能执行工具。")
                        fragments.add(delta["tool_calls"])
                    if text:
                        visible |= bool(text.strip())
                        yield ModelText(text)
                    reason = choice.get("finish_reason")
                    if reason == "length":
                        raise ProviderError("回答已截断，请缩短输入或新开会话。")
                    if reason == "tool_calls":
                        calls = fragments.complete()
                    elif reason == "stop" and fragments.parts:
                        raise ProviderError("工具调用被截断。")
                    elif reason is not None and reason != "stop":
                        raise ProviderError("模型未正常结束，请调整问题后再试。")
                    stopped = reason is not None
        except httpx.TimeoutException:
            raise ProviderError("连接超时，请检查网络后重试。") from None
        except (SSEError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            raise ProviderError("无法解析模型响应，请检查服务状态。") from None
        except httpx.HTTPError:
            raise ProviderError("网络连接中断，请检查网络后重试。") from None
        raise ProviderError("响应为空或意外中断，请重试。")
