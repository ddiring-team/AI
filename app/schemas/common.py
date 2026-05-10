"""공통 도메인 모델 및 타입.

다른 schemas 파일은 모두 이 모듈을 import합니다.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, Field


DateStr = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


ResponseType = Literal[
    "yes_no",
    "three_step",
    "multi_select",
    "emoji",
    "text",
]


# critical 등 강한 표현은 의도적 제외 — AI 의학적 단정 환각 차단 (architecture B-5)
Severity = Literal["info", "warning"]


class ElderProfile(BaseModel):
    name: str
    gender: Literal["M", "F"]


class DailyResponse(BaseModel):
    date: DateStr
    responses: dict[str, str]
