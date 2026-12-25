import argparse
import asyncio
import signal
import sqlite3
import sys
from contextlib import aclosing
from datetime import datetime
from importlib.metadata import version
from uuid import uuid4

from vesper.config import create_provider
from vesper.core.events import Finished, Request, Started, TextDelta
from vesper.core.session import Conversation
from vesper.providers.base import ProviderError
from vesper.storage.db import StorageError, open_db
from vesper.storage.sessions import Sessions

STATUS = {"cancelled": "已停止", "failed": "失败", "interrupted": "中断", "running": "生成中"}


def parser() -> argparse.ArgumentParser:
    app = argparse.ArgumentParser(prog="vesper", description="晚星 · 天色渐晚，我们接着上次聊。")
    app.add_argument(
        "--version", action="version", version="Vesper " + version("vesper-personal-agent")
    )
    commands = app.add_subparsers(dest="command", required=True)
    chat = commands.add_parser("chat", help="开始新会话")
    chat.add_argument(
        "--provider", choices=("fake", "deepseek"), default="fake", help="默认使用本地回声测试"
    )
    chat.add_argument("--model", help="DeepSeek 模型名")
    commands.add_parser("sessions", help="列出本地会话")
    resume = commands.add_parser("resume", help="查看并继续会话")
    resume.add_argument("id", help="会话 ID")
    return app


def visible(text: str) -> str:
    # Never replay terminal control sequences from model output or stored transcripts.
    return "".join(c for c in text if c in "\n\t" or c.isprintable() or c == "\u200d")


def show_history(store: Sessions, sid: str) -> None:
    for row in store.history(sid):
        print("你    " + visible(row.text))
        label = "" if row.status == "completed" else f" [{STATUS[row.status]}]"
        print("晚星  " + visible(row.reply) + label)


async def reply(chat: Conversation, request: Request) -> bool:
    loop = asyncio.get_running_loop()

    def stop(*_):
        loop.call_soon_threadsafe(chat.cancel, request.request_id)

    previous = signal.signal(signal.SIGINT, stop)
    try:
        async with aclosing(chat.send(request)) as events:
            async for event in events:
                if isinstance(event, Started):
                    print("晚星  ", end="", flush=True)
                elif isinstance(event, TextDelta):
                    print(visible(event.text), end="", flush=True)
                elif isinstance(event, Finished):
                    print()
                    if event.detail:
                        print(f"  · {event.detail}", file=sys.stderr)
                    return event.status in ("completed", "cancelled")
    except StorageError as exc:
        print(str(exc), file=sys.stderr)
    finally:
        signal.signal(signal.SIGINT, previous)
    return False


async def run(args: argparse.Namespace, store: Sessions) -> int:
    if args.command == "sessions":
        sessions = store.list_sessions()
        if not sessions:
            print("暂无会话。使用 vesper chat 开始。")
        for item in sessions:
            local = datetime.fromtimestamp(item.updated_at).strftime("%Y-%m-%d %H:%M")
            print(f"{item.id}  {item.provider:<8}  {local}  {visible(item.title)}")
        return 0

    if args.command == "resume":
        session = store.get(args.id)
        sid, name, model = session.id, session.provider, session.model
        print(f"已恢复 {sid}  ·  {name} / {visible(model)}")
        show_history(store, sid)
    else:
        sid, name = uuid4().hex, args.provider
        if name == "fake" and args.model:
            raise ProviderError("--model 仅适用于 DeepSeek。")
        model = "echo" if name == "fake" else (args.model or "").strip()

    try:
        provider = create_provider(name, model)
    except ProviderError as exc:
        if args.command == "resume":
            print(f"只读模式 · {exc}", file=sys.stderr)
            return 0
        raise
    if args.command == "chat":
        label = "fake · 本地回声测试" if name == "fake" else f"DeepSeek · {visible(model)}"
        print(f"新会话 {sid}  ·  {label}")
    print("输入 /exit 退出，生成中按 Ctrl+C 停止。")
    chat = Conversation(store, provider)
    code = 0
    while True:
        try:
            text = input("你    ").strip()
        except EOFError:
            print()
            return code
        if text == "/exit":
            return code
        if not text:
            continue
        req = Request(sid, uuid4().hex, name, model, text)
        code = 0 if await reply(chat, req) else 1


def main() -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        with open_db() as db:
            return asyncio.run(run(args, Sessions(db)))
    except (ProviderError, StorageError) as exc:
        print(str(exc), file=sys.stderr)
    except (OSError, sqlite3.Error):
        print("无法读写本地数据，请检查目录权限、可用空间及数据库占用。", file=sys.stderr)
    except KeyboardInterrupt:
        print()
        return 130
    return 1
