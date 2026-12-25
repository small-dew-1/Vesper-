from dataclasses import replace
from unittest.mock import Mock

import httpx
import pytest

from vesper import settings
from vesper.providers.base import ProviderError
from vesper.providers.completions import CompletionsProvider
from vesper.settings import DEEPSEEK, OPENAI


@pytest.fixture
def vault(monkeypatch, tmp_path):
    store = {}
    backend = Mock()
    backend.set_password.side_effect = lambda s, n, k: store.update({(s, n): k})
    backend.get_password.side_effect = lambda s, n: store.get((s, n))
    backend.delete_password.side_effect = lambda s, n: store.pop((s, n))
    monkeypatch.setenv("VESPER_HOME", str(tmp_path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(settings, "_vault", lambda: backend)
    return backend


def test_vault_scoped_to_profile_and_host(monkeypatch, tmp_path, vault):
    OPENAI.save("saved")
    assert OPENAI.key() == "saved"
    assert DEEPSEEK.saved() is None
    assert replace(OPENAI, url="https://example.org").saved() is None
    monkeypatch.setenv("OPENAI_API_KEY", "override")
    assert OPENAI.key() == "override"
    monkeypatch.delenv("OPENAI_API_KEY")
    OPENAI.forget()
    OPENAI.forget()
    assert OPENAI.saved() is None
    OPENAI.save("saved")
    monkeypatch.setenv("VESPER_HOME", str(tmp_path / "other"))
    assert OPENAI.saved() is None
    assert not list(tmp_path.iterdir())


def test_vault_errors_safe(vault):
    vault.set_password.side_effect = RuntimeError("sensitive")
    for text in [" ", "test\ninvalid", "sensitive"]:
        with pytest.raises(ProviderError) as failure:
            OPENAI.save(text)
        assert "sensitive" not in str(failure.value)


async def test_openai_models_and_chat():
    def handle(request):
        assert request.headers["Authorization"] == "Bearer demo"
        assert request.url.host == "api.openai.com"
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "b"}, {"id": "a"}]})
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text='data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n',
        )

    api = CompletionsProvider(OPENAI, "demo", transport=httpx.MockTransport(handle))
    assert await api.models() == ["a", "b"]
    assert [t async for t in api.stream("a", [])] == ["ok"]


@pytest.mark.parametrize("status", [200, 302, 401, 429])
async def test_bad_model_list_never_leaks_key_or_follows_redirect(status):
    def handle(request):
        assert request.url.host == "api.deepseek.com"
        return httpx.Response(status, text="private", headers={"Location": "https://example.org"})

    api = CompletionsProvider(DEEPSEEK, "private", transport=httpx.MockTransport(handle))
    with pytest.raises(ProviderError) as exc:
        await api.models()
    assert "private" not in str(exc.value)
