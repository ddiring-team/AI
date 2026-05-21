"""POST /ai/daily-summary — 보호자용 일일 종합 요약."""
import logging

from fastapi import APIRouter

from app.agents.daily_summary_graph import run as run_daily_summary_graph
from app.schemas import DailySummaryRequest, DailySummaryResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/daily-summary",
    response_model=DailySummaryResponse,
    summary="[보호자 분석] 일일 종합 요약",
    description=(
        "어르신의 하루치 응답을 보호자용 종합 요약 + 핵심 키워드로 변환합니다.\n\n"
        "**호출 흐름**\n"
        "```\n"
        "어르신 설문 완료                        (front)\n"
        "       ↓\n"
        "   응답 저장                            (spring)\n"
        "       ↓\n"
        "  ★ 이 API 호출 ★                       (spring → fastapi)\n"
        "       ↓\n"
        "   요약 + 키워드 반환                   (fastapi → spring)\n"
        "       ↓\n"
        "보호자 앱에 표시                        (spring → front)\n"
        "```"
    ),
    responses={
        200: {"description": "성공"},
        422: {"description": "입력 검증 실패"},
        500: {"description": "서버 오류"},
    },
)
def daily_summary(request: DailySummaryRequest) -> DailySummaryResponse:
    logger.info("daily_summary called: date=%s", request.daily_response.date)
    return run_daily_summary_graph(request)
