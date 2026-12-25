import pytest

from vesper.agents.chat import ChatAgent
from vesper.agents.registry import AgentDefinition
from vesper.app.bootstrap import Backend, VesperApp, open_app
from vesper.core.events import Finished, Request
from vesper.providers.base import BaseProvider, ProviderError
from vesper.providers.registry import ProviderSpec
from vesper.providers.schemas import ModelCapabilities, ModelCompleted, ModelText


async def test_independent_agent_and_provider_selection(tmp_path):
    inputs = []

    class Recorder(BaseProvider):
        capabilities = ModelCapabilities(history_turns=1)

        async def stream_events(self, request):
            inputs.append(request)
            yield ModelText("answer")
            yield ModelCompleted()

    with open_app(tmp_path) as original:
        spec = ProviderSpec("second", lambda _: Recorder())
        app = VesperApp(
            original.sessions, {**original.backends, "second": Backend("second", provider=spec)}
        )
        agent = AgentDefinition("coach", "Teach with examples")
        app.agents.register(agent, lambda provider, builder, _: ChatAgent(provider, builder))
        with pytest.raises(ValueError):
            app.agents.register(agent, None)
        with pytest.raises(ProviderError):
            app.connect("fake", "echo", "missing")
        chat = app.connect("fake", "echo")
        for key in ("older", "recent"):
            req = Request("s", key, "fake", "echo", key)
            assert [e async for e in chat.send(req)][-1] == Finished("completed")
        other = app.switch_model(
            "s", ("fake", "echo"), "second", "m", confirmed=True, agent_name="coach"
        )
        req = Request("s", "three", "second", "m", "continue")
        assert [e async for e in other.send(req)][-1] == Finished("completed")
        assert inputs[-1].messages == [
            {"role": "system", "content": "Teach with examples"},
            {"role": "user", "content": "recent"},
            {"role": "assistant", "content": "收到：recent"},
            {"role": "user", "content": "continue"},
        ]
        moved = app.switch_model("s", ("second", "m"), "second", "m2")
        req = Request("s", "four", "second", "m2", "next")
        assert [e async for e in moved.send(req)][-1] == Finished("completed")
        assert [m["content"] for m in inputs[-1].messages] == ["continue", "answer", "next"]
