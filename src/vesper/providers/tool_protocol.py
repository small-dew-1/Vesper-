"""DeepSeek wire format stays inside the provider layer."""

from vesper.tools.base import ToolCall

from .schemas import ModelRequest


def build_body(request: ModelRequest) -> dict:
    messages: list[dict] = [dict(m) for m in request.messages]
    body = {"model": request.model, "messages": messages, "stream": True}
    if request.tools:
        # Non-thinking mode avoids needing private reasoning tokens on a later call.
        body["thinking"] = {"type": "disabled"}
        body["tools"] = [{"type": "function", "function": tool} for tool in request.tools]
    for batch in request.rounds:
        calls = [
            {
                "type": "function",
                "id": r.call.call_id,
                "function": {"name": r.call.name, "arguments": r.call.arguments},
            }
            for r in batch.results
        ]
        messages.append({"role": "assistant", "content": batch.text or None, "tool_calls": calls})
        messages.extend(
            {"role": "tool", "tool_call_id": r.call.call_id, "content": r.content}
            for r in batch.results
        )
    return body


class ToolFragments:
    """Assemble interleaved SSE calls by index. No execution until the stream ends."""

    def __init__(self):
        self.parts: dict[int, ToolCall] = {}

    def add(self, deltas: list[dict]) -> None:
        for delta in deltas:
            index = delta["index"]
            if type(index) is not int or not 0 <= index < 8:
                raise ValueError("bad tool index")
            previous = self.parts.get(index, ToolCall("", "", ""))
            function = delta.get("function") or {}
            identifier = delta.get("id") or previous.call_id
            if previous.call_id and identifier != previous.call_id:
                raise ValueError("inconsistent tool id")
            name = previous.name + (function.get("name") or "")
            args = previous.arguments + (function.get("arguments") or "")
            if (
                not isinstance(identifier, str)
                or len(identifier) > 256
                or len(name) > 128
                or len(args) > 32000
            ):
                raise ValueError("invalid tool data")
            self.parts[index] = ToolCall(identifier, name, args)

    def complete(self) -> tuple[ToolCall, ...]:
        calls = tuple(self.parts[i] for i in range(len(self.parts)))
        if not calls or not all(c.name and c.call_id for c in calls):
            raise ValueError("incomplete call")
        return calls
