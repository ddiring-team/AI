"""POST /daily-summary — 보호자용 일일 종합 요약 입출력 스키마."""
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DailyResponse, ElderProfile


class DailySummaryRequest(BaseModel):
    """일일 종합 요약 요청."""

    elder_profile: ElderProfile = Field(description="어르신 정보.")
    daily_response: DailyResponse = Field(
        description="요약 대상 하루치 응답 (date + 카테고리별 응답 dict).",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "elder_profile": {"name": "김순자"},
                    "daily_response": {
                        "date": "2026-05-20",
                        "responses": {
                            "식사": "예",
                            "기분": "그저그래요",
                            "수면": "보통",
                            "통증": "아니요",
                            "자유": "오늘 손주가 와서 좋았어요",
                        },
                    },
                }
            ]
        }
    )


class DailySummaryResponse(BaseModel):
    """일일 종합 요약 응답."""

    summary: str = Field(
        description=(
            "보호자용 종합 요약 (2~3문장, 이모지 없음). "
            "그날 전반적 상태 설명. 패턴 분석·추세 추정은 하지 않음 (weekly-report 담당)."
        ),
        examples=[
            "김순자 어르신은 오늘 식사를 잘 챙기셨고 수면도 평소처럼 보내셨어요. "
            "기분은 조금 가라앉으셨던 듯하지만, 손주가 다녀가서 좋았다고 말씀하셨네요."
        ],
    )
    highlights: list[str] = Field(
        description=(
            "핵심 관찰 포인트 키워드 리스트 (UI 칩/뱃지 표시용). "
            "3~5개 권장, 빈 배열 허용."
        ),
        examples=[["식사 정상", "기분 저조", "수면 보통", "통증 없음", "가족 방문"]],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "summary": (
                        "김순자 어르신은 오늘 식사를 잘 챙기셨고 수면도 평소처럼 보내셨어요. "
                        "기분은 조금 가라앉으셨던 듯하지만, 손주가 다녀가서 좋았다고 말씀하셨네요."
                    ),
                    "highlights": [
                        "식사 정상",
                        "기분 저조",
                        "수면 보통",
                        "통증 없음",
                        "가족 방문",
                    ],
                }
            ]
        }
    )
