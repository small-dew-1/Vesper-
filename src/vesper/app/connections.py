"""Connection operations shared by interactive clients. No conversation writes here."""

from collections.abc import Callable

from vesper.codex import client
from vesper.providers.base import ProviderError
from vesper.providers.completions import CompletionsProvider
from vesper.settings import API_ENDPOINTS, codex_disabled, validate_key


async def catalog(name: str) -> tuple[list[str], str | None]:
    if name == "fake":
        return ["echo"], "echo"
    if name == "codex":
        client.ensure_enabled()
        return await client.models()
    if name not in API_ENDPOINTS:
        raise ProviderError("未知后端。")
    endpoint = API_ENDPOINTS[name]
    return await CompletionsProvider(endpoint, endpoint.key()).models(), None


async def resolve_codex_model(model: str | None) -> str:
    # Persist an actual ID, even when the user chose the account default.
    names, default = await catalog("codex")
    selected = model or default
    if not selected or selected not in names:
        raise ProviderError("请选择 vesper models codex 中列出的模型。")
    return selected


async def connect(
    name: str, read_key: Callable[[], str], show_code: Callable[[str, str], None]
) -> str:
    if name == "codex":
        await client.connect(show_code)
        codex_disabled().unlink(missing_ok=True)
        return "已连接本机 Codex · ChatGPT。"
    endpoint = API_ENDPOINTS[name]
    save = not endpoint.from_env()
    key = validate_key(read_key()) if save else endpoint.key()
    # A rejected replacement must leave the previous working credential intact.
    models = await CompletionsProvider(endpoint, key).models()
    if save:
        endpoint.save(key)
    source = "系统密钥库" if save else f"环境变量 {endpoint.variable}"
    return f"已连接 {name} · {source} · 接口返回 {len(models)} 个模型。"


def disconnect(name: str) -> str:
    if name == "codex":
        path = codex_disabled()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        return "已停用当前 Vesper 配置的 Codex 连接，本机 Codex 仍保持原登录。"
    endpoint = API_ENDPOINTS[name]
    endpoint.forget()
    hint = f" 环境变量 {endpoint.variable} 仍然有效。" if endpoint.from_env() else ""
    return f"系统密钥库中已无此配置的 {name} 密钥。" + hint


def agent_modes(name: str) -> tuple[str, ...]:
    """Expose supported modes before authentication. connect() checks the model again."""
    return ("chat", "tools") if name in ("deepseek", "fake") else ("chat",)


async def diagnose(name: str) -> str:
    if name == "fake":
        return "本地回声 · 离线可用 · chat / tools"
    if name == "codex":
        client.ensure_enabled()
        async with client.session(isolated=True) as rpc:
            await client.require_chatgpt(rpc)
            return f"Codex CLI {rpc.version} · 已登录 ChatGPT · chat"
    endpoint = API_ENDPOINTS[name]
    source = (
        f"环境变量 {endpoint.variable}"
        if endpoint.from_env()
        else ("系统密钥库" if endpoint.saved() else "未设置密钥")
    )
    modes = " / ".join(agent_modes(name))
    return f"{source} · {endpoint.url} · {modes}（未联网验证）"
