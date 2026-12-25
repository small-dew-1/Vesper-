import argparse
import asyncio
import signal
import sqlite3
import sys
from contextlib import aclosing
from datetime import datetime
from importlib.metadata import version
from uuid import uuid4

from vesper.app.bootstrap import BACKENDS, VesperApp, open_app
from vesper.app.connections import resolve_codex_model
from vesper.cli import connections
from vesper.core.events import (
    CheckpointSaved,
    Finished,
    Request,
    Started,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from vesper.core.repository import SessionRepository, StorageError
from vesper.core.runtime import ConversationRuntime
from vesper.providers.base import ProviderError

STATUS = {"cancelled": "已停止", "failed": "失败", "interrupted": "中断", "running": "生成中"}


def parser() -> argparse.ArgumentParser:
    app = argparse.ArgumentParser(prog="vesper", description="晚星 · 天色渐晚，我们接着上次聊。")
    app.add_argument(
        "--version", action="version", version="Vesper " + version("vesper-personal-agent")
    )
    commands = app.add_subparsers(dest="command", required=True)
    connections.register(commands)
    commands.add_parser("desktop", help="打开 PySide6 原生桌面端")
    chat = commands.add_parser("chat", help="开始新会话")
    chat.add_argument(
        "--provider", choices=tuple(BACKENDS), default="fake", help="默认使用本地回声测试"
    )
    chat.add_argument("--model", help="指定模型名")
    commands.add_parser("sessions", help="列出本地会话")
    resume = commands.add_parser("resume", help="查看并继续会话")
    resume.add_argument("id", help="会话 ID")
    for command in (chat, resume):
        command.add_argument("--agent", default="chat", help="选择 chat 或 tools，默认 chat")
    return app


def visible(text: str) -> str:
    # Never replay terminal control sequences from model output or stored transcripts.
    return "".join(c for c in text if c in "\n\t" or c.isprintable() or c == "\u200d")


def show_history(store: SessionRepository, sid: str) -> None:
    for row in store.history(sid):
        print("你    " + visible(row.text))
        label = "" if row.status == "completed" else f" [{STATUS[row.status]}]"
        print("晚星  " + visible(row.reply) + label)


async def reply(chat: ConversationRuntime, request: Request) -> bool:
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
                elif isinstance(event, ToolStarted):
                    print(f"\n  · 调用 {visible(event.name)}", flush=True)
                elif isinstance(event, ToolFinished):
                    print(f"  · 完成 {visible(event.name)}", flush=True)
                elif isinstance(event, CheckpointSaved):
                    print(f"  · 已保存第 {event.step} 步\n晚星  ", end="", flush=True)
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


async def select_model(
    app: VesperApp, sid: str, current: tuple[str, str], agent: str, words: list[str]
) -> ConversationRuntime | None:
    name, model = current
    if len(words) == 1:
        print(
            f"当前 {name} / {visible(model)}。/model <后端> [模型名]，可用后端：{', '.join(app.backends)}"
        )
        return None
    if len(words) > 3 or words[1] not in app.backends:
        raise ProviderError("用法：/model <后端> [模型名]，输入 /model 查看后端。")
    target = words[1]
    if target != name:
        history = app.sessions.recent_completed(sid, 10)
        if history:
            print("下轮会随输入发送以下成功对话：")
            for message in history:
                print(f"  {message['role']}  {visible(message['content'])}")
        answer = input(f"后续输入和最多 10 轮成功历史将交给 {target}，输入 yes 确认：")
        if answer.strip().lower() != "yes":
            print("已取消切换。")
            return None
    chosen = words[2] if len(words) == 3 else None
    if target == "codex":
        chosen = await resolve_codex_model(chosen)
    return app.switch_model(
        sid,
        current,
        target,
        chosen,
        confirmed=True,
        agent_name=agent,
    )


async def run(args: argparse.Namespace, app: VesperApp) -> int:
    store = app.sessions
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
        model = app.backends[name].select_model(args.model)

    agent = args.agent
    try:
        if name == "codex":
            model = await resolve_codex_model(model)
        chat = app.connect(name, model, agent)
    except ProviderError as exc:
        if args.command == "resume":
            print(f"只读模式 · {exc}", file=sys.stderr)
            chat = None
        else:
            raise
    if args.command == "chat":
        backend = app.backends[name]
        label = backend.label if backend.fixed_model else f"{backend.label} · {visible(model)}"
        print(f"新会话 {sid}  ·  {label}")
    print(
        "/connect 连接，/models 列表，/model 切换模型，/agent 切换助手，"
        "/continue 恢复检查点，/exit 退出，生成中按 Ctrl+C 停止。"
    )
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
        words = text.split()
        if words[0] in ("/connect", "/models", "/doctor"):
            try:
                action = words[0][1:]
                if len(words) > 2 or (action == "doctor" and len(words) > 1):
                    raise ProviderError("用法：/connect [后端]、/models [后端]、/doctor。")
                target = words[1] if len(words) == 2 else (name if action == "models" else None)
                connected = await connections.command(action, target)
                if action == "connect":
                    if connected == name:
                        # Rebuild only the client whose credential was rotated.
                        chat = app.connect(name, model, agent)
                    print("使用 /model <后端> [模型名] 切换当前会话。")
            except EOFError:
                return code
            except ProviderError as exc:
                print(str(exc), file=sys.stderr)
            continue
        if words[0] == "/agent":
            if len(words) != 2:
                print(f"当前 {agent}。/agent <名称>，可用：{', '.join(app.agents.names())}")
                continue
            try:
                chat = app.connect(name, model, words[1])
                agent = words[1]
                print(f"当前 Agent：{visible(agent)}")
            except ProviderError as exc:
                print(str(exc), file=sys.stderr)
            continue
        if text == "/continue":
            try:
                resumed, req = app.resume_run(sid)
                if (req.provider, req.model) != (name, model):
                    raise StorageError("会话模型已变化，请重新加载会话。")
                code = 0 if await reply(resumed, req) else 1
            except (ProviderError, StorageError) as exc:
                print(str(exc), file=sys.stderr)
            continue
        if words[0] == "/model":
            try:
                switched = await select_model(app, sid, (name, model), agent, words)
            except EOFError:
                return code
            except (ProviderError, StorageError) as exc:
                print(str(exc), file=sys.stderr)
                continue
            if switched is None or switched.target is None:
                continue
            chat = switched
            name, model = switched.target
            print(f"已切换到 {name} / {visible(model)}，继续当前会话。")
            continue
        if chat is None:
            print("只读模式，请通过 /model 选择可用后端。", file=sys.stderr)
            continue
        req = Request(sid, uuid4().hex, name, model, text)
        code = 0 if await reply(chat, req) else 1


def main() -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        if args.command == "desktop":
            try:
                from vesper.desktop.window import launch
            except ImportError as exc:
                if exc.name != "PySide6":
                    if not (exc.name or "").startswith(("PySide6.", "shiboken6")):
                        raise
                    print(
                        "Qt 组件加载失败。请尝试独立的 CPython 3.12 环境，参见 README。",
                        file=sys.stderr,
                    )
                    return 1
                print(
                    "未安装桌面组件。请执行 uv sync --locked --extra desktop 或 "
                    'pip install "vesper-personal-agent[desktop]"。',
                    file=sys.stderr,
                )
                return 1
            return launch()
        if args.command in ("doctor", "connect", "disconnect", "models"):
            asyncio.run(connections.command(args.command, getattr(args, "provider", None)))
            return 0
        with open_app() as app:
            return asyncio.run(run(args, app))
    except (ProviderError, StorageError) as exc:
        print(str(exc), file=sys.stderr)
    except (OSError, sqlite3.Error):
        print("无法读写本地数据，请检查目录权限、可用空间及数据库占用。", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print()
        return 130
    return 1
