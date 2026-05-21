"""POST /weekly-report — 7일치 패턴 분석 + 보호자용 리포트 입출력 스키마."""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DailyResponse, DateStr, ElderProfile, Severity


class Pattern(BaseModel):
    """주간 응답 데이터에서 관찰된 패턴 1개.

    환각 방어 4종 후처리 검증을 통과한 항목만 응답에 포함됨 (architecture B-5).
    """

    category: str = Field(
        description="패턴이 관찰된 카테고리. stats.categories에 실제 존재하는 값만 허용.",
        examples=["식사"],
    )
    observation: str = Field(
        description="한 줄 관찰 메모. '진단/처방/임상' 등 의학 단정 표현 금지.",
        examples=["주중 식사를 거르신 날이 2회 관찰됨"],
    )
    severity: Severity = Field(
        description=(
            "패턴 심각도.\n"
            "- `info`: 관찰됨, 즉각 대응 불필요\n"
            "- `warning`: 보호자 확인 필요 (예: 부정 응답 누적)"
        ),
        examples=["warning"],
    )
    evidence_dates: list[DateStr] = Field(
        description="근거 날짜 (YYYY-MM-DD). 입력 weekly_responses에 실제 존재하는 날짜만 허용.",
        examples=[["2026-05-15", "2026-05-18"]],
    )


class WeeklyReportRequest(BaseModel):
    """주간 리포트 생성 요청."""

    elder_profile: ElderProfile = Field(description="어르신 정보.")
    start_date: DateStr = Field(
        description="리포트 시작 날짜 (YYYY-MM-DD). end_date 이전이어야 함.",
        examples=["2026-05-14"],
    )
    end_date: DateStr = Field(
        description="리포트 종료 날짜 (YYYY-MM-DD).",
        examples=["2026-05-20"],
    )
    weekly_responses: list[DailyResponse] = Field(
        description="기간 내 일자별 응답 (7일 권장, 길이 강제 X, 빈 배열 허용).",
    )

    @model_validator(mode="after")
    def check_date_order(self):
        if self.start_date > self.end_date:
            raise ValueError("start_date must be <= end_date")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "elder_profile": {"name": "김순자"},
                    "start_date": "2026-05-14",
                    "end_date": "2026-05-20",
                    "weekly_responses": [
                        {"date": "2026-05-14", "responses": {"식사": "예", "기분": "보통"}},
                        {"date": "2026-05-15", "responses": {"식사": "아니요", "기분": "외로움"}},
                        {"date": "2026-05-16", "responses": {"식사": "예", "기분": "보통"}},
                        {"date": "2026-05-17", "responses": {"식사": "예", "기분": "외로움"}},
                        {"date": "2026-05-18", "responses": {"식사": "아니요", "기분": "그저그래요"}},
                        {"date": "2026-05-19", "responses": {"식사": "예", "기분": "외로움"}},
                        {"date": "2026-05-20", "responses": {"식사": "예", "기분": "보통"}},
                    ],
                }
            ]
        }
    )


class WeeklyReportResponse(BaseModel):
    """주간 리포트 생성 응답."""

    report: str = Field(
        description="보호자용 자연어 리포트 (3~6문장, 이모지 없음).",
        examples=[
            "김순자 어르신의 한 주는 전반적으로 평온하셨어요. "
            "식사는 대체로 잘 챙기셨지만 주중 2회 거르신 날이 있었네요. "
            "기분 면에서는 외로움을 느끼시는 날이 종종 있어 보였어요."
        ],
    )
    stats: dict[str, Any] = Field(
        description=(
            "코드로 산출한 통계 (LLM 환각 차단).\n"
            "- `date_range`: {start, end, days_with_response, total_days}\n"
            "- `categories`: 응답에 등장한 카테고리 목록 (정렬)\n"
            "- `by_category[키].timeline`: [{date, value}, ...] 날짜순\n"
            "- `by_category[키].value_counts`: {답변: 횟수}"
        ),
    )
    patterns: list[Pattern] = Field(
        description="관찰된 패턴 리스트 (환각 방어 후처리 통과한 것만). 빈 배열 가능.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "report": (
                        "김순자 어르신의 한 주는 전반적으로 평온하셨어요. "
                        "식사는 대체로 잘 챙기셨지만 주중 2회 거르신 날이 있었네요. "
                        "기분 면에서는 외로움을 느끼시는 날이 종종 있어 보였어요. "
                        "한 번 따뜻한 안부 전화 드리면 좋을 것 같아요."
                    ),
                    "stats": {
                        "date_range": {
                            "start": "2026-05-14",
                            "end": "2026-05-20",
                            "days_with_response": 7,
                            "total_days": 7,
                        },
                        "categories": ["기분", "식사"],
                        "by_category": {
                            "식사": {
                                "timeline": [
                                    {"date": "2026-05-14", "value": "예"},
                                    {"date": "2026-05-15", "value": "아니요"},
                                ],
                                "value_counts": {"예": 5, "아니요": 2},
                            }
                        },
                    },
                    "patterns": [
                        {
                            "category": "식사",
                            "observation": "주중 식사를 거르신 날이 2회 관찰됨",
                            "severity": "warning",
                            "evidence_dates": ["2026-05-15", "2026-05-18"],
                        }
                    ],
                }
            ]
        }
    )
