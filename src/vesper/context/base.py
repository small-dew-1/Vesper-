from abc import ABC, abstractmethod

from vesper.core.events import Request
from vesper.core.messages import Message


class BaseContextBuilder(ABC):
    @abstractmethod
    def build(self, request: Request) -> list[Message]:
        """Construct the model input including the current message exactly once."""
