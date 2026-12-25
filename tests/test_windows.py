"""Generate a real CTRL_C_EVENT in a private console, never in the caller's console."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from vesper.storage.db import open_db
from vesper.storage.sessions import Sessions


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console integration")
def test_ctrl_c_then_continue(tmp_path):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    probe = """
import ctypes, signal, subprocess, sys
signal.signal(signal.SIGINT, lambda *_: None)
with subprocess.Popen([sys.argv[1], 'chat'], stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
    child.stdin.write(b'a'*180+b'\\n')
    child.stdin.flush()
    first = b''
    while not first.endswith(b'aaa'):
        chunk = child.stdout.read(1)
        assert chunk, first
        first += chunk
    assert ctypes.windll.kernel32.GenerateConsoleCtrlEvent(0, 0)
    rest, _ = child.communicate(b'next\\n/exit\\n', timeout=10)
    assert child.returncode == 0, (child.returncode, rest)
    assert b'next' in rest, rest
"""
    exe = Path(sys.executable).with_name("vesper.exe")
    subprocess.run(
        [sys.executable, "-c", probe, str(exe)],
        env={**os.environ, "VESPER_HOME": str(tmp_path)},
        startupinfo=startup,
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        timeout=20,
        check=True,
    )
    with open_db(tmp_path) as db:
        store = Sessions(db)
        sid = store.list_sessions()[0].id
        assert [row.status for row in store.history(sid)] == ["cancelled", "completed"]
