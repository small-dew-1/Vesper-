"""A single-operation stdio session. Commands are serialized, events may race replies."""

import asyncio
import json
import os
import re
import shutil
import subprocess
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from vesper.providers.base import ProviderError


def child_env() -> dict[str, str]:
    # Pass through the local Codex profile and OS prerequisites, not API credentials.
    allowed = {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "HOMEDRIVE",
        "HOMEPATH",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "TMP",
        "TEMP",
        "TMPDIR",
        "PROGRAMDATA",
        "CODEX_HOME",
        "LANG",
        "LC_ALL",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "NO_PROXY",
        "XDG_CONFIG_HOME",
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
    }
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def executable() -> str:
    path = shutil.which("codex")
    if not path:
        raise ProviderError("找不到 codex，请安装 Codex CLI 并检查 PATH。")
    return os.path.abspath(path)


async def stop(process: asyncio.subprocess.Process) -> None:
    if process.stdin:
        process.stdin.close()
    try:
        await asyncio.wait_for(process.wait(), 2)
    except TimeoutError:
        with suppress(ProcessLookupError):
            process.kill()
        await process.wait()


_verified_binary: tuple[str, int, int] | None = None


async def check_protocol(binary: str) -> None:
    global _verified_binary
    stat = os.stat(binary)
    identity = (binary, stat.st_mtime_ns, stat.st_size)
    if identity == _verified_binary:
        return
    # Older servers can silently ignore unknown experimental fields. Verify the
    # installed schema before allowing any conversation to reach the server.
    with TemporaryDirectory() as folder:
        process = await asyncio.create_subprocess_exec(
            binary,
            "app-server",
            "generate-json-schema",
            "--experimental",
            "--out",
            folder,
            cwd=folder,
            env=child_env(),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            code = await asyncio.wait_for(process.wait(), 15)
            schema = Path(folder, "v2", "ThreadStartParams.json")
            if not code and schema.is_file():
                fields = json.loads(schema.read_bytes())["properties"]
                if {
                    "isolatedDynamicTools",
                    "ephemeral",
                    "environments",
                    "allowProviderModelFallback",
                } <= fields.keys():
                    _verified_binary = identity
                    return
            raise ProviderError("Codex 缺少临时线程隔离能力，请更新 CLI。")
        finally:
            await stop(process)


class Rpc:
    def __init__(self, process: asyncio.subprocess.Process, cwd: str):
        self.process = process
        self.cwd = cwd
        self.version = ""
        self.sequence = 0
        self.pending: deque[dict] = deque()

    async def write(self, data: dict) -> None:
        stream = self.process.stdin
        assert stream is not None
        stream.write(json.dumps(data, ensure_ascii=False).encode("utf-8") + b"\n")
        await stream.drain()

    async def read(self) -> dict:
        stream = self.process.stdout
        assert stream is not None
        while True:
            line = await stream.readline()
            if not line:
                raise ProviderError("Codex 连接已关闭，请运行 vesper doctor。")
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ProviderError("Codex 消息格式异常。")
            if "method" not in message or "id" not in message:
                return message
            # No approval, dynamic tools or token exchange from this client.
            await self.write(
                {"id": message["id"], "error": {"code": -32601, "message": "Unsupported"}}
            )

    async def call(self, method: str, params: dict) -> dict:
        self.sequence += 1
        async with asyncio.timeout(30):
            await self.write({"id": self.sequence, "method": method, "params": params})
            while True:
                msg = await self.read()
                if "method" in msg:
                    if len(self.pending) >= 512:
                        raise ProviderError("Codex 通知过多。")
                    self.pending.append(msg)
                elif msg.get("id") == self.sequence:
                    if "error" in msg or not isinstance(msg.get("result"), dict):
                        raise ProviderError(f"Codex 请求失败（{method}），请检查登录和版本。")
                    return msg["result"]

    async def event(self) -> tuple[str, dict]:
        msg = self.pending.popleft() if self.pending else await self.read()
        return msg["method"], msg.get("params") or {}

    async def cancel(self, method: str, params: dict) -> None:
        with suppress(TimeoutError, OSError, ProviderError, ValueError, KeyError, TypeError):
            async with asyncio.timeout(2):
                await self.call(method, params)


@asynccontextmanager
async def session(*, isolated: bool = False) -> AsyncIterator[Rpc]:
    binary = executable()
    try:
        if isolated:
            await check_protocol(binary)
        with TemporaryDirectory() as cwd:
            process = await asyncio.create_subprocess_exec(
                binary,
                "app-server",
                cwd=cwd,
                # Let Vesper own Ctrl+C and send turn/interrupt before terminating Codex.
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
                start_new_session=os.name != "nt",
                env=child_env(),
                limit=4 * 1024 * 1024,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                rpc = Rpc(process, cwd)
                info = await rpc.call(
                    "initialize",
                    {
                        "clientInfo": {
                            "name": "vesper",
                            "version": version("vesper-personal-agent"),
                        },
                        "capabilities": {"experimentalApi": True},
                    },
                )
                # Never display the raw user agent, which may include host information.
                match = re.search(r"/(\d+\.\d+\.\d+[.\w-]*)", info.get("userAgent", ""))
                if match:
                    rpc.version = match.group(1)
                await rpc.write({"method": "initialized", "params": {}})
                yield rpc
            finally:
                await stop(process)
    except TimeoutError:
        raise ProviderError("Codex 请求超时。") from None
    except OSError:
        raise ProviderError("无法启动或连接 Codex，请检查 CLI 和目录权限。") from None
    except (KeyError, ValueError, TypeError, AttributeError, IndexError):
        raise ProviderError("无法解析 Codex 协议，请检查 CLI 版本。") from None
