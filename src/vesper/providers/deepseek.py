import httpx

from vesper.settings import DEEPSEEK

from .completions import CompletionsProvider
from .schemas import ModelCapabilities

ENDPOINT = DEEPSEEK.url + "/chat/completions"


class DeepSeekProvider(CompletionsProvider):
    capabilities = ModelCapabilities(tool_calling=True)

    def __init__(self, key: str, *, transport: httpx.AsyncBaseTransport | None = None):
        super().__init__(DEEPSEEK, key, transport=transport)
