"""LLM 클라이언트 팩토리. 4개 그래프가 공통으로 사용."""
from functools import lru_cache

from langchain_anthropic import ChatAnthropic

from app.core.config import get_settings


@lru_cache
def get_llm(model: str) -> ChatAnthropic:
    return ChatAnthropic(
        model=model,
        api_key=get_settings().anthropic_api_key,
    )
