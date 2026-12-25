import os

from vesper.providers.base import ProviderError


def deepseek_key() -> str:
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise ProviderError("请先设置环境变量 DEEPSEEK_API_KEY。")
    return key
