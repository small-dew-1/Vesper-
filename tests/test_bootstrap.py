import pytest

from vesper.agents.base import AgentText, BaseAgent
from vesper.agents.chat import ChatAgent
from vesper.app.bootstrap import Backend, VesperApp, open_app
from vesper.core.events import Finished, Request
from vesper.core.repository import StorageError
from vesper.providers.base import ProviderError
from vesper.providers.fake import FakeProvider


def test_fake_and_missing_provider(tmp_path):
    with open_app(tmp_path) as app:
        fake = app.backends["fake"]
        assert fake.select_model(None) == "echo"
        with pytest.raises(ProviderError, match="--model"):
            fake.select_model("something")
        chat = app.connect("fake", "echo")
        assert isinstance(chat.agent, ChatAgent)
        assert isinstance(chat.agent.provider, FakeProvider)
        with pytest.raises(ProviderError):
            app.connect("missing", "model")


async def test_register_external_runtime(tmp_path):
    class External(BaseAgent):
        async def run(self, request):
            yield AgentText("external answer")

    backend = Backend("External", lambda repo, model: External())
    with open_app(tmp_path) as original:
        app = VesperApp(original.sessions, {"external": backend})
        chat = app.connect("external", "demo")
        req = Request("s", "one", "external", "demo", "hi")
        assert [e async for e in chat.send(req)][-1] == Finished("completed")
        assert app.sessions.history("s")[0].reply == "external answer"
        assert "external" not in original.backends


@pytest.mark.parametrize(("provider", "model"), [("deepseek", "echo"), ("fake", "other")])
async def test_stale_request_is_rejected_before_storage(tmp_path, provider, model):
    with open_app(tmp_path) as app:
        runtime = app.connect("fake", "echo")
        with pytest.raises(StorageError, match="不匹配"):
            await anext(runtime.send(Request("s", "one", provider, model, "private")))
        assert app.sessions.list_sessions() == []
