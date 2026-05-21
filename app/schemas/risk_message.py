"""POST /risk-message — 보호자용 위험 알림 문구 생성 입출력 스키마."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ElderProfile, Severity


RiskType = Literal["consecutive_no", "frequency", "immediate"]


class RiskInfo(BaseModel):
    """Spring이 감지한 위험 정보."""

    type: RiskType = Field(
        description=(
            "위험 종류.\n"
            "- `consecutive_no`: 연속 부정 응답 (예: 식사 3일 연속 거부)\n"
            "- `frequency`: 빈도 누적 (예: 통증 호소 빈번)\n"
            "- `immediate`: 즉시 위험 (1회 발생, 예: 낙상)"
        ),
        examples=["consecutive_no"],
    )
    category: str = Field(
        description="위험 카테고리. Spring이 자유롭게 부여 (예: '식사', '기분', '통증').",
        examples=["식사"],
    )
    details: dict[str, Any] = Field(
        description=(
            "위험 상세 정보. type별로 구조가 다름 (Spring과 합의된 키 사용).\n"
            "- `consecutive_no`: {\"days\": int, \"missing_dates\": [...]}\n"
            "- `frequency`: {\"count\": int, \"period\": str}\n"
            "- `immediate`: {\"trigger_response\": str}"
        ),
        examples=[{"days": 3, "missing_dates": ["2026-05-17", "2026-05-18", "2026-05-19"]}],
    )


class RiskMessageRequest(BaseModel):
    """위험 알림 문구 생성 요청."""

    elder_profile: ElderProfile = Field(description="어르신 정보.")
    risk_info: RiskInfo = Field(description="Spring이 감지한 위험 정보.")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "elder_profile": {"name": "김순자"},
                    "risk_info": {
                        "type": "consecutive_no",
                        "category": "식사",
                        "details": {
                            "days": 3,
                            "missing_dates": [
                                "2026-05-17",
                                "2026-05-18",
                                "2026-05-19",
                            ],
                        },
                    },
                }
            ]
        }
    )


class RiskMessageResponse(BaseModel):
    """위험 알림 문구 생성 응답."""

    message: str = Field(
        description="보호자용 알림 문구 (1~2문장, 이모지 없음).",
        examples=[
            "김순자 어르신께서 최근 3일간 식사를 잘 못 챙기신 것 같아요. "
            "한 번 확인 부탁드려요."
        ],
    )
    severity: Severity = Field(
        description=(
            "위험 심각도 (AI 판단).\n"
            "- `info`: 관찰됨, 즉각 대응 불필요\n"
            "- `warning`: 보호자 직접 확인 필요"
        ),
        examples=["warning"],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "message": (
                        "김순자 어르신께서 최근 3일간 식사를 잘 못 챙기신 것 같아요. "
                        "한 번 확인 부탁드려요."
                    ),
                    "severity": "warning",
                }
            ]
        }
    )
