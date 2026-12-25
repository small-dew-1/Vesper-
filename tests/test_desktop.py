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
            and w.chat.rows.itemAt(3).widget().body.text().startswith("收到")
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
    until(lambda: window.chat.rows.itemAt(1).widget().body.text().startswith("收到"))
    window.close()
    until(lambda: not window.jobs and not window.isVisible())
    with open_app() as app:
        assert app.sessions.history(window.sid)[0].status == "cancelled"
