"""Exercise the real Qt event loop against an isolated profile without live accounts."""

import os
import time

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from vesper.app.bootstrap import open_app
from vesper.desktop.window import MainWindow


@pytest.fixture(scope="module")
def qt():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


def until(check, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if check():
            return
        time.sleep(0.005)
    pytest.fail("Qt event timed out")


@pytest.fixture
def window(qt, monkeypatch, tmp_path):
    monkeypatch.setenv("VESPER_HOME", str(tmp_path))
    for key in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    w = MainWindow()
    w.show()
    until(lambda: not w.jobs)
    assert not w.readonly and not w.loading, w.notice.text()
    yield w
    w.close()
    until(lambda: not w.jobs)
    w.deleteLater()
    qt.processEvents()


def test_send_stop_and_send_again(window):
    w = window
    w.edit.setPlainText("晚星")
    QTest.keyClick(w.edit, Qt.Key_Return)
    until(lambda: not w.jobs)
    w.edit.setPlainText("停止" * 100)
    w.composer.send.click()
    until(
        lambda: (
            w.chat.rows.count() >= 5
            and w.chat.rows.itemAt(3).widget().body.toPlainText().startswith("收到")
        )
    )
    w.composer.send.click()
    until(lambda: not w.jobs)
    w.edit.setPlainText("继续")
    w.submit()
    until(lambda: not w.jobs)
    with open_app() as app:
        rows = app.sessions.history(w.sid)
        assert [r.status for r in rows] == ["completed", "cancelled", "completed"]
        assert rows[-1].reply == "收到：继续"
        assert len(app.sessions.recent_completed(w.sid, 10)) == 4


def test_close_during_generation(window):
    window.edit.setPlainText("long" * 50)
    window.submit()
    until(lambda: window.chat.rows.itemAt(1).widget().body.toPlainText().startswith("收到"))
    window.close()
    until(lambda: not window.jobs and not window.isVisible())
    with open_app() as app:
        assert app.sessions.history(window.sid)[0].status == "cancelled"


def test_cross_client_and_lease(window):
    import subprocess
    import sys

    def cli(*args, text):
        return subprocess.run(
            [sys.executable, "-m", "vesper", *args],
            check=False,
            input=text + "\n/exit\n",
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )

    sid = cli("chat", text="来自终端").stdout.split()[1]
    w = window
    w.refresh()
    until(lambda: not w.jobs)
    w.sidebar.list.setCurrentRow(0)
    until(lambda: not w.jobs)
    assert w.sid == sid and w.history[0].text == "来自终端"
    w.edit.setPlainText("很长" * 350)
    w.submit()
    until(lambda: w.answer.body.toPlainText().startswith("收到"))
    busy = cli("resume", sid, text="并发")
    assert busy.returncode == 1 and "正在回复" in busy.stderr
    w.send_or_stop()
    until(lambda: not w.jobs)
    w.edit.setPlainText("来自桌面")
    w.submit()
    until(lambda: not w.jobs)
    assert "来自桌面" in cli("resume", sid, text="回到终端").stdout
    w.refresh()
    until(lambda: not w.jobs)
    assert w.history[-1].text == "回到终端"


def test_change_session_during_stream(window):
    w = window
    sid = w.sid
    w.edit.setPlainText("first" * 15)
    w.submit()
    until(lambda: bool(w.sessions))
    w.new_session()
    until(lambda: not w.loading)
    w.edit.setPlainText("临时草稿")
    w.submit()
    until(lambda: not w.jobs)
    assert len(w.history) == 1 and w.history[0].reply == "收到：临时草稿"
    w.select(sid)
    until(lambda: not w.jobs)
    assert w.history[0].reply == "收到：" + "first" * 15
    w.sidebar.search.setText("first")
    assert sum(not w.sidebar.list.item(i).isHidden() for i in range(2)) == 1


def test_switch_confirmation_model_failure_and_read_only(window, monkeypatch):
    from vesper.desktop.connections import Connections
    from vesper.settings import ApiEndpoint

    monkeypatch.setattr(ApiEndpoint, "saved", lambda self: None)
    w = window
    w.edit.setPlainText("first")
    w.submit()
    until(lambda: not w.jobs)
    w.models.click()
    d = w.dialog
    until(lambda: not d.job)
    d.provider.setCurrentIndex(d.provider.findData("deepseek"))
    until(lambda: not d.job)
    assert d.preview[0]["content"] == "first"
    d.model.setCurrentText("test")
    monkeypatch.setattr(Connections, "confirm", lambda self: False)
    d.apply.click()
    assert w.target == ("fake", "echo")
    monkeypatch.setattr(Connections, "confirm", lambda self: True)
    d.apply.click()
    until(lambda: not d.job)
    assert "DEEPSEEK_API_KEY" in d.message.text() and w.target == ("fake", "echo")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")
    d.apply.click()
    until(lambda: w.dialog is None and not w.jobs)
    assert w.target == ("deepseek", "test")
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    w.refresh()
    until(lambda: not w.jobs)
    assert w.readonly and w.history[0].text == "first"
    with open_app() as app:
        assert "test-secret" not in "".join(app.sessions.db.iterdump())


def test_connect_masked_key_and_catalog(window, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    from PySide6.QtWidgets import QLineEdit

    from vesper.app import connections
    from vesper.settings import ApiEndpoint

    saved = Mock()
    monkeypatch.setattr(ApiEndpoint, "saved", lambda self: "private" if saved.called else None)
    monkeypatch.setattr(ApiEndpoint, "save", saved)
    monkeypatch.setattr(
        connections.CompletionsProvider, "models", AsyncMock(return_value=["demo", "new"])
    )
    window.settings()
    d = window.dialog
    until(lambda: not d.job)
    d.provider.setCurrentIndex(d.provider.findData("openai"))
    until(lambda: not d.job)
    assert d.secret.echoMode() == QLineEdit.Password
    d.secret.setText("private")
    d.login.click()
    until(lambda: not d.job)
    saved.assert_called_once_with("private")
    assert not d.secret.text() and d.model.count() == 2
    assert "private" not in d.status.text() + d.message.text()
    d.reject()
    assert window.target == ("fake", "echo")


def test_cancel_device_login(window, monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    from vesper.app import connections

    cancelled = []

    async def wait_for_user(show):
        show("https://auth.openai.com/codex/device", "private")
        try:
            await asyncio.sleep(60)
        finally:
            cancelled.append(True)

    monkeypatch.setattr(connections, "diagnose", AsyncMock(return_value="未登录"))
    monkeypatch.setattr(connections.client, "connect", wait_for_user)
    window.settings()
    d = window.dialog
    until(lambda: not d.job)
    d.provider.setCurrentIndex(d.provider.findData("codex"))
    until(lambda: not d.job)
    d.login.click()
    until(lambda: d.device.isVisible())
    d.reject()
    until(lambda: window.dialog is None and not window.jobs)
    assert cancelled
    with open_app() as app:
        assert "private" not in "".join(app.sessions.db.iterdump())


def test_clock_and_checkpoint(window):
    import json
    from dataclasses import asdict

    from vesper.core.events import CheckpointSaved, Request
    from vesper.providers.schemas import ToolRound
    from vesper.tools.base import ToolCall, ToolResult

    w = window
    w.clock.click()
    until(lambda: not w.jobs)
    assert w.agent == "tools"
    assert "当前时间" in w.history[-1].reply
    assert "检查点" in w.composer.hint.text()
    assert not w.resume.isVisible()
    with open_app() as app:
        repo = app.sessions
        req = Request(w.sid, "old", "fake", "echo", "time", "tools")
        repo.start_turn(req)
        batch = ToolRound("", (ToolResult(ToolCall("a", "get_current_time", "{}"), "12:00"),))
        repo.journal.record(
            "old", CheckpointSaved(1, json.dumps({"version": 1, "rounds": [asdict(batch)]}))
        )
        repo.finish("old", "cancelled", "")
    w.refresh()
    until(lambda: not w.jobs)
    assert w.resume.isVisible() and w.checkpoint.resume_payload is None
    w.resume.click()
    until(lambda: not w.jobs)
    assert w.history[-1].reply == "当前时间：12:00" and not w.resume.isVisible()


def test_plain_text_and_wrapping(window):
    w = window
    w.resize(820, 590)
    row = w.chat.append("<b>原始消息</b>" + "a" * 250)
    until(lambda: row.body.isVisible())
    assert "<b>" in row.body.toPlainText()
    assert row.body.height() > row.body.fontMetrics().height() * 3
    row.copy.click()
    assert QApplication.clipboard().text() == row.body.toPlainText()


def test_compact_view_and_history_batches(window):
    from vesper.core.repository import Transcript

    w = window
    w.resize(820, 510)
    until(lambda: not w.chat.art.isVisible())
    assert w.height() <= 510 and w.composer.send.isVisible()
    rows = [Transcript(str(i), "ok", "completed") for i in range(24)]
    w.chat.show_history(rows)
    assert len(w.chat.earlier) == 4
    w.chat.rows.itemAt(0).widget().click()
    until(lambda: not w.chat.earlier)
    assert w.chat.rows.itemAt(0).widget().body.toPlainText() == "0"
    assert w.chat.rows.itemAt(46).widget().body.toPlainText() == "23"
