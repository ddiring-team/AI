"""POST /risk-message — 보호자용 위험 알림 문구 생성 입출력 스키마."""
from typing import Any, Literal

from pydantic import BaseModel

from app.schemas.common import ElderProfile, Severity


RiskType = Literal["consecutive_no", "frequency", "immediate"]


class RiskInfo(BaseModel):
    type: RiskType
    category: str
    details: dict[str, Any]


class RiskMessageRequest(BaseModel):
    elder_profile: ElderProfile
    risk_info: RiskInfo


class RiskMessageResponse(BaseModel):
    message: str
    severity: Severity
