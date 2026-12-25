import os

from vesper.providers.base import Provider, ProviderError
from vesper.providers.fake import FakeProvider


def create_provider(name: str, model: str) -> Provider:
    if name == "fake":
        return FakeProvider(delay=0.025)
    if name != "deepseek":
        raise ProviderError("当前版本不支持该后端，请升级 Vesper。")
    if not model.strip():
        raise ProviderError("请用 --model 指定 DeepSeek 模型名。")
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise ProviderError("请先设置环境变量 DEEPSEEK_API_KEY。")
    from vesper.providers.deepseek import DeepSeekProvider

    return DeepSeekProvider(key)
