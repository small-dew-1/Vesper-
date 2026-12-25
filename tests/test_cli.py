import os
import subprocess
import sys

from vesper.core.events import Request
from vesper.storage.db import open_db
from vesper.storage.sessions import Sessions


def cli(home, *args, text=""):
    env = {**os.environ, "VESPER_HOME": str(home)}
    env.pop("DEEPSEEK_API_KEY", None)
    return subprocess.run(
        [sys.executable, "-m", "vesper", *args],
        check=False,
        env=env,
        input=text,
        encoding="utf-8",
        capture_output=True,
        timeout=15,
    )


def test_help_and_empty(tmp_path):
    assert "resume" in cli(tmp_path, "--help").stdout
    assert cli(tmp_path, "chat", text="   \n/exit\n").returncode == 0
    assert "暂无会话" in cli(tmp_path, "sessions").stdout


def test_repl_and_restart(tmp_path):
    output = cli(tmp_path, "chat", "--provider", "fake", text="你好🌙\n世界\n/exit\n")
    assert output.returncode == 0, output.stderr
    assert "收到：你好🌙" in output.stdout
    listing = cli(tmp_path, "sessions").stdout
    assert "你好🌙" in listing
    sid = listing.split()[0]
    again = cli(tmp_path, "resume", sid, text="再见\n")
    assert again.returncode == 0
    assert "收到：世界" in again.stdout and "收到：再见" in again.stdout
    with open_db(tmp_path) as db:
        assert len(Sessions(db).history(sid)) == 3


def test_unknown_or_unavailable(tmp_path):
    assert cli(tmp_path, "resume", "missing").returncode == 1
    assert "--model" in cli(tmp_path, "chat", "--provider", "deepseek").stderr
    assert (
        "DEEPSEEK_API_KEY"
        in cli(tmp_path, "chat", "--provider", "deepseek", "--model", "test").stderr
    )
    with open_db(tmp_path) as db:
        store = Sessions(db)
        store.begin(Request("s", "r", "deepseek", "test", "hi"))
        store.finish("r", "completed", "hello")
    output = cli(tmp_path, "resume", "s", text="no\n")
    assert "只读" in output.stderr and "hello" in output.stdout


def test_concurrent_clients(tmp_path):
    with open_db(tmp_path) as db:
        store = Sessions(db)
        store.begin(Request("s", "r", "fake", "echo", "hi"))
        busy = cli(tmp_path, "resume", "s", text="again\n")
        assert busy.returncode == 1 and "正在回复" in busy.stderr
        assert cli(tmp_path, "chat", text="other\n").returncode == 0
        assert len(store.list_sessions()) == 2
        assert len(store.history("s")) == 1
