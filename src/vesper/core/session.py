"""v0.1.0 constructor kept for clients that pass a provider directly."""

from vesper.agents.chat import ChatAgent
from vesper.context.builder import SlidingWindowContextBuilder
from vesper.providers.base import BaseProvider

from .repository import SessionRepository
from .runtime import RENEW_SECONDS, ConversationRuntime


class Conversation(ConversationRuntime):
    def __init__(self, sessions: SessionRepository, provider: BaseProvider):
        agent = ChatAgent(provider, SlidingWindowContextBuilder(sessions))
        super().__init__(sessions, agent, renew_seconds=RENEW_SECONDS)
