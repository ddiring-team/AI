"""POST /ai/daily-summary — 보호자용 일일 종합 요약 (dummy 응답)."""
import logging

from fastapi import APIRouter

from app.schemas import DailySummaryRequest, DailySummaryResponse


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/daily-summary", response_model=DailySummaryResponse)
def daily_summary(request: DailySummaryRequest) -> DailySummaryResponse:
    """TODO: LangGraph 일일 요약 그래프 연결."""
    logger.info("daily_summary called: date=%s", request.daily_response.date)
    return DailySummaryResponse(
        summary="[dummy] 일일 요약 미구현",
        highlights=[],
    )
