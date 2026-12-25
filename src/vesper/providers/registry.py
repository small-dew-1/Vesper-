"""Model connections are built lazily so offline sessions need no credentials."""

from collections.abc import Callable
from dataclasses import dataclass

from vesper.settings import OPENAI, deepseek_key

from .base import BaseProvider, ProviderError
from .fake import FakeProvider


@dataclass(frozen=True)
class ProviderSpec:
    label: str
    factory: Callable[[str], BaseProvider]
    fixed_model: str | None = None


def _deepseek(model: str) -> BaseProvider:
    if not model.strip():
        raise ProviderError("请用 --model 指定 DeepSeek 模型名。")
    from .deepseek import DeepSeekProvider

    return DeepSeekProvider(deepseek_key())


def _openai(model: str) -> BaseProvider:
    if not model.strip():
        raise ProviderError("请用 --model 指定 OpenAI 模型名。")
    from .completions import CompletionsProvider

    return CompletionsProvider(OPENAI, OPENAI.key())


PROVIDERS = {
    "fake": ProviderSpec("fake · 本地回声测试", lambda _: FakeProvider(delay=0.025), "echo"),
    "deepseek": ProviderSpec("DeepSeek", _deepseek),
    "openai": ProviderSpec("OpenAI API", _openai),
}
