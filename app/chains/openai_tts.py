"""OpenAI TTS 호출 (비동기). gpt-4o-mini-tts 사용.

`instructions` 파라미터로 어르신 친화 톤을 고정 지정 (config.py).
응답은 mp3 바이너리로 반환 — S3 업로드에 그대로 사용.
"""
from functools import lru_cache

from openai import AsyncOpenAI

from app.core.config import get_settings


@lru_cache
def _client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=get_settings().openai_api_key)


async def synthesize(text: str) -> bytes:
    """텍스트 → mp3 바이너리. 실패 시 예외 raise (호출자가 처리)."""
    s = get_settings()
    response = await _client().audio.speech.create(
        model=s.tts_model,
        voice=s.tts_voice,
        input=text,
        instructions=s.tts_instructions,
        response_format=s.tts_output_format,
    )
    return response.content
