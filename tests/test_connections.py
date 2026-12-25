from unittest.mock import AsyncMock, Mock

import pytest

from vesper.app import connections
from vesper.app.bootstrap import open_app
from vesper.cli import connections as commands
from vesper.cli.main import parser, run
from vesper.codex import client
from vesper.providers.base import ProviderError
from vesper.settings import OPENAI, ApiEndpoint


@pytest.fixture(autouse=True)
def profile(tmp_path, monkeypatch):
    monkeypatch.setenv("VESPER_HOME", str(tmp_path))
    for env in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(ApiEndpoint, "saved", lambda self: None)
    monkeypatch.setattr("vesper.app.bootstrap.executable", lambda: "codex")


async def test_verify_before_replace(monkeypatch, capsys):
    save = Mock()
    monkeypatch.setattr(ApiEndpoint, "save", save)
    monkeypatch.setattr(commands, "read_key", lambda: "sensitive")
    models = AsyncMock(side_effect=[ProviderError("认证失败"), ["a"], ["b"]])
    monkeypatch.setattr(connections.CompletionsProvider, "models", models)
    with pytest.raises(ProviderError):
        await commands.command("connect", "openai")
    save.assert_not_called()
    await commands.command("connect", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "env-sensitive")
    monkeypatch.setattr(commands, "read_key", lambda: pytest.fail())
    await commands.command("connect", "openai")
    save.assert_called_once_with("sensitive")
    await commands.command("disconnect", "openai")
    out = capsys.readouterr().out
    assert "sensitive" not in out and "仍然有效" in out


async def test_no_secret_input_through_pipe(monkeypatch):
    monkeypatch.setattr(commands.sys.stdin, "isatty", lambda: False)
    with pytest.raises(ProviderError, match="交互式"):
        await commands.command("connect", "deepseek")


async def test_disconnect_codex_only_affects_this_profile(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv(OPENAI.variable, "private")
    connect = AsyncMock()
    monkeypatch.setattr(client, "connect", connect)
    await commands.command("disconnect", "codex")
    await commands.command("doctor")
    out = capsys.readouterr().out
    assert "已停用" in out and "private" not in out and "OPENAI_API_KEY" in out
    with pytest.raises(ProviderError, match="停用"):
        await connections.catalog("codex")
    assert not (tmp_path / "state.db").exists()
    await commands.command("connect", "codex")
    connect.assert_awaited_once()
    client.ensure_enabled()


async def test_model_commands_do_not_become_chat(monkeypatch, tmp_path, capsys):
    models = AsyncMock(return_value=(["m", "n"], "m"))
    monkeypatch.setattr(client, "models", models)
    prompts = iter(
        ["first", "/models codex", "/model codex", "yes", "/model codex missing", "/model", "/exit"]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(prompts))
    with open_app(tmp_path) as app:
        assert await run(parser().parse_args(["chat"]), app) == 0
        [s] = app.sessions.list_sessions()
        assert (s.provider, s.model) == ("codex", "m")
        assert len(app.sessions.history(s.id)) == 1
    output = capsys.readouterr()
    assert "m  (默认)" in output.out and "当前 codex / m" in output.out
    assert "user  first" in output.out and "请选择" in output.err
    models.side_effect = ProviderError("需要登录")
    prompts = iter(["/model fake", "yes", "second", "/exit"])
    with open_app(tmp_path) as app:
        assert await run(parser().parse_args(["resume", s.id]), app) == 0
        assert app.sessions.get(s.id).provider == "fake"
        assert len(app.sessions.history(s.id)) == 2
    assert "只读" in capsys.readouterr().err


async def test_rejected_switch_never_calls_codex(monkeypatch, tmp_path):
    models = AsyncMock()
    monkeypatch.setattr(client, "models", models)
    prompts = iter(["/model codex", "no", "/exit"])
    monkeypatch.setattr("builtins.input", lambda _: next(prompts))
    with open_app(tmp_path) as app:
        assert await run(parser().parse_args(["chat"]), app) == 0
        assert app.sessions.list_sessions() == []
    models.assert_not_awaited()


async def test_openai_capability_and_key_not_in_session(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    with open_app(tmp_path) as app:
        with pytest.raises(ProviderError, match="工具"):
            app.connect("openai", "m", "tools")
        chat = app.connect("openai", "m")
        assert chat.target == ("openai", "m")
        assert "private" not in "".join(app.sessions.db.iterdump())
