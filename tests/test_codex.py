import asyncio
import json
import sys
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from vesper.app.bootstrap import open_app
from vesper.codex import client, rpc
from vesper.core.events import Finished, Request, TextDelta
from vesper.providers.base import ProviderError


@pytest.fixture
def server(monkeypatch, tmp_path):
    monkeypatch.setenv("VESPER_HOME", str(tmp_path))
    conn = AsyncMock()
    conn.cwd = "empty"

    @asynccontextmanager
    async def session(*, isolated):
        assert isolated
        yield conn

    monkeypatch.setattr(client, "session", session)
    monkeypatch.setattr("vesper.app.bootstrap.executable", lambda: "codex")
    return conn


CHAT = {"account": {"type": "chatgpt", "email": "private"}}
LOGIN = {
    "loginId": "a",
    "verificationUrl": "https://auth.openai.com/codex/device",
    "userCode": "demo",
}


async def test_login_device_and_recheck(server):
    server.call.side_effect = [{"account": None}, LOGIN, CHAT]
    server.event.side_effect = [
        ("account/login/completed", {"loginId": "other", "success": False}),
        ("account/login/completed", {"loginId": "a", "success": True}),
    ]
    seen = []
    await client.connect(lambda url, code: seen.append((url, code)))
    assert seen == [(LOGIN["verificationUrl"], "demo")]
    assert [c.args[0] for c in server.call.await_args_list] == [
        "account/read",
        "account/login/start",
        "account/read",
    ]
    server.cancel.assert_not_called()


async def test_cancel_login_and_reject_api_billing(server):
    server.call.side_effect = [
        {"account": None},
        LOGIN,
        {"account": {"type": "apiKey"}},
    ]
    server.event.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await client.connect(lambda *_: None)
    server.cancel.assert_awaited_once_with("account/login/cancel", {"loginId": "a"})
    with pytest.raises(ProviderError, match="计费"):
        await client.connect(lambda *_: pytest.fail())


async def test_existing_login_and_model_pagination(server):
    server.call.side_effect = [
        CHAT,
        CHAT,
        {"data": [{"model": "a"}, {"model": "hidden", "hidden": True}], "nextCursor": "cursor"},
        {"data": [{"model": "b", "isDefault": True}]},
    ]
    await client.connect(lambda *_: pytest.fail())
    assert await client.models() == (["a", "b"], "b")
    assert server.call.await_args.args[1]["cursor"] == "cursor"
    assert not any(c.args[0] == "account/login/start" for c in server.call.await_args_list)


THREAD = {
    "model": "m",
    "modelProvider": "openai",
    "sandbox": {"type": "readOnly", "networkAccess": False},
    "approvalPolicy": "never",
    "thread": {"id": "t", "ephemeral": True},
}
TURN = {"turn": {"id": "u"}}
IDS = {"threadId": "t", "turnId": "u", "itemId": "i"}
DELTA = ("item/agentMessage/delta", {**IDS, "delta": "好"})
END = ("turn/completed", {"threadId": "t", "turn": {"id": "u", "status": "completed"}})


@pytest.mark.parametrize(
    "bad",
    [
        {"model": "other"},
        {"sandbox": {"type": "readOnly", "networkAccess": True}},
        {"thread": {"id": "t", "ephemeral": False}},
        {"approvalPolicy": "on-request"},
    ],
)
async def test_no_prompt_before_isolation_checked(server, bad):
    server.call.return_value = {**THREAD, **bad}
    with pytest.raises(ProviderError):
        await client.start_thread(server, "m")
    assert server.call.await_count == 1


async def test_switch_history_stream_and_storage(server, tmp_path):
    server.call.side_effect = [CHAT, THREAD, TURN]
    server.event.side_effect = [
        ("item/reasoning/textDelta", {**IDS, "delta": "private"}),
        (DELTA[0], {**IDS, "turnId": "old", "delta": "private"}),
        DELTA,
        ("item/completed", {**IDS, "item": {"type": "agentMessage", "id": "i", "text": "好"}}),
        END,
    ]
    with open_app(tmp_path) as app:
        app.sessions.start_turn(Request("s", "a", "fake", "echo", "before"))
        app.sessions.finish("a", "completed", "prior")
        chat = app.switch_model("s", ("fake", "echo"), "codex", "m", confirmed=True)
        events = [e async for e in chat.send(Request("s", "b", "codex", "m", "当前"))]
        assert events[1:] == [TextDelta("好"), Finished("completed")]
        assert app.sessions.history("s")[-1].reply == "好"
        assert "private" not in "".join(app.sessions.db.iterdump())
    options = server.call.await_args_list[1].args[1]
    assert (
        options["ephemeral"] and options["isolatedDynamicTools"] and options["dynamicTools"] == []
    )
    assert options["environments"] == [] and options["sandbox"] == "read-only"
    assert json.loads(server.call.await_args.args[1]["input"][0]["text"]) == {
        "history": [
            {"role": "user", "content": "before"},
            {"role": "assistant", "content": "prior"},
        ],
        "current": "当前",
    }


async def test_interrupt_and_failed_turn(server):
    server.call.return_value = TURN
    server.event.side_effect = [
        DELTA,
        (
            "turn/completed",
            {"threadId": "t", "turn": {"id": "u", "status": "failed", "error": "secret"}},
        ),
    ]
    stream = client.answer(server, "t", "q")
    assert await anext(stream) == "好"
    await stream.aclose()
    server.cancel.assert_awaited_once_with("turn/interrupt", {"threadId": "t", "turnId": "u"})
    with pytest.raises(ProviderError, match="未正常"):
        await anext(client.answer(server, "t", "q"))


async def test_real_pipes_reject_approvals_keep_early_events(monkeypatch):
    for name in ["OPENAI_API_KEY", "DEEPSEEK_API_KEY", "OTHER_TOKEN"]:
        monkeypatch.setenv(name, "secret")
    script = """
import os,sys,json
assert not any(k in os.environ for k in ("OPENAI_API_KEY","DEEPSEEK_API_KEY","OTHER_TOKEN"))
req=json.loads(input())
print(json.dumps({"id":1,"method":"approve","params":{}}),flush=True)
assert json.loads(input())["error"]["code"]==-32601
print(json.dumps({"method":"early","params":{"n":1}}))
print(json.dumps({"id":req["id"],"result":{"ok":True}}),flush=True)
msg=json.loads(input())
print(json.dumps({"id":msg["id"],"error":{"message":"secret"}}),flush=True)
"""
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-c", script, env=rpc.child_env(), stdin=-1, stdout=-1
    )
    wire = rpc.Rpc(proc, "empty")
    try:
        assert await wire.call("initialize", {}) == {"ok": True}
        assert await wire.event() == ("early", {"n": 1})
        with pytest.raises(ProviderError) as failure:
            await wire.call("turn/start", {})
        assert "secret" not in str(failure.value)
        with pytest.raises(ProviderError, match="关闭"):
            await wire.event()
    finally:
        await rpc.stop(proc)
    assert proc.returncode == 0


async def test_old_cli_rejected(monkeypatch):
    proc = AsyncMock()
    proc.stdin = None
    proc.wait.return_value = 0
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=proc))
    with pytest.raises(ProviderError, match="隔离"):
        await rpc.check_protocol(sys.executable)
