import os

from vesper.providers.base import BaseProvider, ProviderError


def deepseek_key() -> str:
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise ProviderError("请先设置环境变量 DEEPSEEK_API_KEY。")
    return key


def create_provider(name: str, model: str) -> BaseProvider:
    """Compatibility wrapper for v0.1.0 clients."""
    from vesper.providers.registry import PROVIDERS

    spec = PROVIDERS.get(name)
    if spec is None:
        raise ProviderError("当前版本不支持该后端，请升级 Vesper。")
    return spec.factory(model)
