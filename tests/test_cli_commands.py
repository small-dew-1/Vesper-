import os
import subprocess
import sys

from vesper.app.bootstrap import open_app


def test_cli_commands(tmp_path):
    env = {**os.environ, "VESPER_HOME": str(tmp_path)}
    env.pop("DEEPSEEK_API_KEY", None)
    result = subprocess.run(
        [sys.executable, "-m", "vesper", "chat", "--agent", "tools"],
        env=env,
        input="/model\n/model deepseek test\nno\n现在几点\n/continue\n/agent chat\n现在几点\n/exit\n",
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=15,
    )
    assert "已取消切换" in result.stdout
    assert "当前时间：" in result.stdout
    assert "收到：现在几点" in result.stdout
    assert "get_current_time" in result.stdout
    assert "检查点" in result.stderr
    with open_app(tmp_path) as app:
        [session] = app.sessions.list_sessions()
        assert session.provider == "fake"
        assert len(app.sessions.history(session.id)) == 2
