"""POST /weekly-report — 7일치 패턴 분석 + 보호자용 리포트 입출력 스키마."""
from typing import Any

from pydantic import BaseModel, model_validator

from app.schemas.common import DailyResponse, DateStr, ElderProfile, Severity


class Pattern(BaseModel):
    """evidence_dates는 환각 방어 #4 후처리 검증의 키 (architecture B-5)."""

    category: str
    observation: str
    severity: Severity
    evidence_dates: list[DateStr]


class WeeklyReportRequest(BaseModel):
    elder_profile: ElderProfile
    start_date: DateStr
    end_date: DateStr
    weekly_responses: list[DailyResponse]

    @model_validator(mode="after")
    def check_date_order(self):
        if self.start_date > self.end_date:
            raise ValueError("start_date must be <= end_date")
        return self


class WeeklyReportResponse(BaseModel):
    report: str
    stats: dict[str, Any]
    patterns: list[Pattern]
