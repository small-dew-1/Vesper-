"""CLI presentation for account operations. Never accept a key as a command argument."""

import argparse
import getpass
import sys
import warnings

from vesper.app import connections
from vesper.app.bootstrap import BACKENDS
from vesper.providers.base import ProviderError
from vesper.settings import API_ENDPOINTS

ONLINE = ("codex", *API_ENDPOINTS)


def register(commands: argparse._SubParsersAction) -> None:
    for name, description in [
        ("doctor", "检查连接状态与认证方式"),
        ("models", "列出模型"),
        ("connect", "连接本机 Codex 或配置 API Key"),
        ("disconnect", "停用 Codex 或移除保存的密钥"),
    ]:
        command = commands.add_parser(name, help=description)
        if name != "doctor":
            command.add_argument(
                "provider",
                choices=tuple(BACKENDS) if name == "models" else ONLINE,
                nargs="?" if name != "disconnect" else None,
            )


def read_key() -> str:
    if not sys.stdin.isatty():
        raise ProviderError("请在交互式终端输入 API Key，或使用对应的环境变量。")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass("API Key（隐藏输入，验证后保存到系统密钥库）：")
    except (getpass.GetPassWarning, EOFError):
        raise ProviderError("无法安全读取 API Key。") from None


def show_code(url: str, code: str) -> None:
    if not sys.stdout.isatty():
        raise ProviderError("请在交互式终端完成设备登录，或单独运行 codex login。")
    print(f"请在浏览器中打开 {url}，输入一次性设备码 {code}。请勿分享此代码。", flush=True)


async def command(action: str, name: str | None = None) -> str | None:
    if action == "doctor":
        for backend in BACKENDS:
            try:
                status = await connections.diagnose(backend)
            except ProviderError as exc:
                status = str(exc)
            print(f"{backend:<10} {status}", flush=True)
    elif action == "models":
        if not name:
            for backend, spec in BACKENDS.items():
                print(f"{backend:<10} {spec.label}")
            print("使用 vesper models <后端> 查询该连接的模型。")
            return
        names, default = await connections.catalog(name)
        for model in names:
            print(model + ("  (默认)" if model == default else ""))
        if name in API_ENDPOINTS:
            print("列表包含账号可见的模型，请选用支持 Chat Completions 的模型。")
    elif action == "connect":
        if not name:
            name = input(f"连接后端（{', '.join(ONLINE)}）：").strip()
        if name not in ONLINE:
            raise ProviderError("请选择 codex、deepseek 或 openai。")
        print(await connections.connect(name, read_key, show_code))
        return name
    elif action == "disconnect" and name:
        print(connections.disconnect(name))
    return None
