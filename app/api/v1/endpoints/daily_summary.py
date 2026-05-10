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
    description="어르신의 하루치 응답을 보호자용 종합 요약으로 변환합니다.",
)
def daily_summary(request: DailySummaryRequest) -> DailySummaryResponse:
    logger.info("daily_summary called: date=%s", request.daily_response.date)
    return run_daily_summary_graph(request)
