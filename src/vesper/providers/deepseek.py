import json
from collections.abc import AsyncGenerator

import httpx
from httpx_sse import SSEError, aconnect_sse

from .base import BaseProvider, ProviderError
from .errors import http_error
from .schemas import ModelCompleted, ModelEvent, ModelRequest, ModelText

ENDPOINT = "https://api.deepseek.com/chat/completions"


class DeepSeekProvider(BaseProvider):
    def __init__(self, key: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self._key = key
        self._transport = transport

    async def stream_events(self, request: ModelRequest) -> AsyncGenerator[ModelEvent, None]:
        # One client per turn keeps credentials and stream lifetime bound to this request.
        headers = {"Authorization": f"Bearer {self._key}"}
        body = {"model": request.model, "messages": request.messages, "stream": True}
        timeout = httpx.Timeout(90.0, connect=15.0)
        stopped = visible = False
        try:
            async with (
                httpx.AsyncClient(transport=self._transport, timeout=timeout) as client,
                aconnect_sse(client, "POST", ENDPOINT, headers=headers, json=body) as source,
            ):
                if not source.response.is_success:
                    raise ProviderError(http_error(source.response.status_code))
                async for event in source.aiter_sse():
                    if event.data == "[DONE]":
                        if stopped and visible:
                            yield ModelCompleted()
                            return
                        break
                    chunk = json.loads(event.data)
                    choice = chunk["choices"][0]
                    text = choice.get("delta", {}).get("content")
                    if stopped or (text is not None and not isinstance(text, str)):
                        raise ValueError("unexpected chunk")
                    if text:
                        visible |= bool(text.strip())
                        yield ModelText(text)
                    reason = choice.get("finish_reason")
                    if reason == "length":
                        raise ProviderError("回答已截断，请缩短输入或新开会话。")
                    if reason is not None and reason != "stop":
                        raise ProviderError("模型未正常结束，请调整问题后再试。")
                    stopped = reason == "stop"
        except httpx.TimeoutException:
            raise ProviderError("连接超时，请检查网络后重试。") from None
        except (SSEError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            raise ProviderError("无法解析模型响应，请检查服务状态。") from None
        except httpx.HTTPError:
            raise ProviderError("网络连接中断，请检查网络后重试。") from None
        raise ProviderError("响应为空或意外中断，请重试。")
