"""POST /daily-summary — 보호자용 일일 종합 요약 입출력 스키마."""
from pydantic import BaseModel

from app.schemas.common import DailyResponse, ElderProfile


class DailySummaryRequest(BaseModel):
    elder_profile: ElderProfile
    daily_response: DailyResponse


class DailySummaryResponse(BaseModel):
    summary: str
    highlights: list[str]
