"""Compatibility entry point for v0.1.0 callers. New clients use app.bootstrap."""

from vesper.providers.base import BaseProvider, ProviderError
from vesper.providers.registry import PROVIDERS


def create_provider(name: str, model: str) -> BaseProvider:
    spec = PROVIDERS.get(name)
    if spec is None:
        raise ProviderError("当前版本不支持该后端，请升级 Vesper。")
    return spec.factory(model)
