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

    log_level: str = "INFO"

    # architecture C-2: docker volume으로 영속화 예정
    sqlite_path: str = "/app/data/checkpoints.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
