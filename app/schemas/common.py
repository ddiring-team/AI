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
    """어르신 정적 프로필 (호칭·톤 생성용)."""

    name: str = Field(
        description="어르신 이름. 변환된 발화의 호칭에 사용됨 (예: '{name} 어르신').",
        examples=["김순자"],
    )


class DailyResponse(BaseModel):
    """하루치 체크리스트 응답."""

    date: DateStr = Field(
        description="응답 날짜 (YYYY-MM-DD 형식).",
        examples=["2026-05-19"],
    )
    responses: dict[str, str] = Field(
        description=(
            "카테고리별 응답. key=카테고리명(Spring이 자유롭게 부여), "
            "value=답변 텍스트. 예: {\"식사\": \"예\", \"기분\": \"외로움\"}"
        ),
        examples=[{"식사": "예", "기분": "외로움"}],
    )
