"""애플리케이션 설정 (환경 변수 로더)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 그래프 호출 시점에만 필요 — 서버 startup은 키 없이도 동작
    anthropic_api_key: str | None = None

    # architecture: 고빈도 호출은 Haiku, 주간 리포트만 Sonnet
    question_transform_model: str = "claude-haiku-4-5-20251001"
    risk_message_model: str = "claude-haiku-4-5-20251001"
    daily_summary_model: str = "claude-haiku-4-5-20251001"
    weekly_report_model: str = "claude-sonnet-4-6"

    # OpenAI TTS (transform-questions의 audio_url 생성)
    openai_api_key: str | None = None
    tts_model: str = "gpt-4o-mini-tts"
    tts_voice: str = "nova"
    tts_instructions: str = (
        "차분하고 따뜻한 톤으로, 천천히 또박또박. 어르신께 말씀드리듯이."
    )
    tts_output_format: str = "mp3"

    # AWS S3 (TTS 오디오 저장, IAM User access key 방식)
    aws_s3_access_key_id: str | None = None
    aws_s3_secret_access_key: str | None = None
    aws_s3_bucket: str | None = None
    aws_s3_region: str = "ap-northeast-2"
    s3_tts_prefix: str = "tts/"
    tts_presigned_expires_sec: int = 604800  # 7일 (IAM User access key 한도)

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
